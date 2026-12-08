"""Opt-in, usage-aware account selection and idle-window warm-up for claude, codex and agy accounts.

Configuration lives in $XDG_CONFIG_HOME/agent-account-usage/config.toml; a tool without a
section keeps its current behavior. Shared state lives in each tool's account directory and is
updated under a file lock, so concurrent sessions and the launchd tick can use it safely.
"""

import concurrent.futures
import contextlib
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
TOOLS = ("claude", "codex", "agy")
CONFIG_KEYS = {"profiles", "auto_select", "warmup"}
LIMIT_PERCENT = 90
# Anthropic's longest prompt-cache TTL; sessions in the same directory within it can share prefixes.
CACHE_AFFINITY_SECONDS = 3600
USAGE_MAX_AGE_SECONDS = 300
WARMUP_MIN_INTERVAL_SECONDS = 3600
WARMUP_TIMEOUT_SECONDS = 300
LOCAL_WINDOW_MINUTES = 300
SESSION_RETENTION_SECONDS = 86400
# A window whose reset is still about one full window away has not been started by any request.
IDLE_WINDOW_SLACK_SECONDS = 120
WARMUP_PROMPT = "Reply with the single word OK."
CLAUDE_USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
RUNNER_MARKERS = {"claude": "claude_account.sh", "codex": "agent_accounts.py", "agy": "agent_accounts.py"}
NON_SESSION_ARGUMENTS = {"-h", "--help", "-v", "-V", "--version", "help"}


class UsageError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


# A redirect would forward the bearer token to another host, so the opener refuses them.
OPENER = urllib.request.build_opener(_NoRedirect)


def config_root():
    root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    if not root.is_absolute():
        raise ValueError("XDG_CONFIG_HOME must be an absolute path")
    return root


def config_path():
    return config_root() / "agent-account-usage" / "config.toml"


def account_directory(tool):
    return config_root() / f"{tool}-account"


def profile_home(tool, name):
    root = account_directory(tool) / "accounts" / name
    return root if tool == "claude" else root / "home"


def is_registered(tool, name):
    root = account_directory(tool) / "accounts" / name
    return (root / ("login-profiles.json" if tool == "claude" else "identity")).is_file()


def load_config(tool):
    """Return the tool's section, or None when the feature is not enabled for it."""
    path = config_path()
    if not path.exists():
        return None
    if sys.version_info < (3, 11):
        raise ValueError(f"{path} needs Python 3.11 or later to read")
    import tomllib  # Imported late so launches without a config keep working on older Python.

    with path.open("rb") as stream:
        data = tomllib.load(stream)
    unknown = set(data) - set(TOOLS)
    if unknown:
        raise ValueError(f"{path}: unknown sections: {', '.join(sorted(unknown))}")
    section = data.get(tool)
    if section is None:
        return None
    if set(section) - CONFIG_KEYS:
        raise ValueError(f"{path}: [{tool}] unknown keys: {', '.join(sorted(set(section) - CONFIG_KEYS))}")
    profiles = section.get("profiles")
    if not isinstance(profiles, list) or not profiles or len(set(profiles)) != len(profiles):
        raise ValueError(f"{path}: [{tool}] profiles must be a non-empty list of distinct profile names")
    for name in profiles:
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9_][a-z0-9_.-]*", name):
            raise ValueError(f"{path}: [{tool}] invalid profile name: {name!r}")
        if not is_registered(tool, name):
            raise ValueError(f"{path}: [{tool}] profile is not registered: {name}; run {tool}-account auth-login {name}")
    for key in ("auto_select", "warmup"):
        if not isinstance(section.get(key, False), bool):
            raise ValueError(f"{path}: [{tool}] {key} must be true or false")
    return {"profiles": profiles, "auto_select": section.get("auto_select", False),
            "warmup": section.get("warmup", False)}


@contextlib.contextmanager
def file_lock(path, blocking=True):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        yield True
    finally:
        os.close(descriptor)


@contextlib.contextmanager
def state(tool):
    """Read-modify-write the tool's shared usage state under an exclusive lock."""
    directory = account_directory(tool)
    path = directory / "usage-state.json"
    with file_lock(directory / "usage-state.lock"):
        if path.is_symlink():
            raise ValueError(f"{path} must not be a symlink")
        try:
            data = json.loads(path.read_text())
        except FileNotFoundError:
            data = {}
        for key, empty in (("usage", {}), ("sessions", []), ("warmups", {})):
            data.setdefault(key, empty)
        yield data
        descriptor, temporary = tempfile.mkstemp(prefix=".usage-state.", dir=directory)
        try:
            with os.fdopen(descriptor, "w") as stream:
                json.dump(data, stream, indent=2, sort_keys=True)
                stream.write("\n")
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temporary)
            raise


def parse_time(value):
    return None if value is None else datetime.fromisoformat(value).timestamp()


def fetch_claude(name):
    directory = profile_home("claude", name)
    # Claude Code names a profile's keychain item after its CLAUDE_CONFIG_DIR.
    service = "Claude Code-credentials-" + hashlib.sha256(str(directory).encode()).hexdigest()[:8]
    result = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                            capture_output=True, text=True, timeout=10, check=False)
    if result.returncode != 0:
        raise UsageError("no keychain login")
    oauth = json.loads(result.stdout)["claudeAiOauth"]
    # Never refresh here: Claude Code owns the refresh token and rotates it on its next request.
    if oauth.get("expiresAt", 0) / 1000 <= time.time():
        raise UsageError("access token expired")
    request = urllib.request.Request(CLAUDE_USAGE_URL, headers={
        "Authorization": f"Bearer {oauth['accessToken']}", "anthropic-beta": "oauth-2025-04-20"})
    try:
        with OPENER.open(request, timeout=10) as response:
            body = json.load(response)
    except urllib.error.HTTPError as error:
        raise UsageError(f"usage API returned HTTP {error.code}") from None
    except urllib.error.URLError as error:
        raise UsageError(f"usage API unreachable: {error.reason}") from None
    windows = []
    for key, minutes in (("five_hour", 300), ("seven_day", 10080)):
        window = body.get(key)
        if window is not None:
            windows.append({"minutes": minutes, "used": float(window["utilization"]),
                            "resets": parse_time(window.get("resets_at"))})
    return windows


def fetch_codex(name):
    import codex_account_provider

    try:
        result = codex_account_provider.rate_limits(profile_home("codex", name))
    except RuntimeError as error:
        raise UsageError(str(error)) from None
    limits = result.get("rateLimits") or {}
    windows = []
    for key in ("primary", "secondary"):
        window = limits.get(key)
        if window is not None:
            windows.append({"minutes": int(window["windowDurationMins"]), "used": float(window["usedPercent"]),
                            "resets": window.get("resetsAt")})
    return windows


FETCHERS = {"claude": fetch_claude, "codex": fetch_codex}


def refresh_usage(tool, names, max_age=USAGE_MAX_AGE_SECONDS, now=None):
    """Fetch stale readings; one process fetches while concurrent launches wait and reuse its result."""
    if tool not in FETCHERS:
        return
    with file_lock(account_directory(tool) / "usage-refresh.lock"):
        now = time.time() if now is None else now
        with state(tool) as data:
            stale = [name for name in names
                     if now - data["usage"].get(name, {}).get("fetched", 0) >= max_age]
        if not stale:
            return
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(stale)) as pool:
            futures = {name: pool.submit(FETCHERS[tool], name) for name in stale}
        readings = {}
        for name, future in futures.items():
            try:
                readings[name] = {"fetched": now, "windows": future.result()}
            except Exception as error:  # noqa: BLE001 - any failed reading falls back to the local estimate.
                readings[name] = {"fetched": now, "error": str(error) or type(error).__name__}
        with state(tool) as data:
            data["usage"].update(readings)


def live_pids(tool, pids):
    if not pids:
        return set()
    result = subprocess.run(["ps", "-o", "pid=,command=", "-p", ",".join(map(str, sorted(pids)))],
                            capture_output=True, text=True, check=False)
    alive = set()
    for line in result.stdout.splitlines():
        pid, _, command = line.strip().partition(" ")
        # Guard against PID reuse: only a still-running account wrapper keeps its session alive.
        if RUNNER_MARKERS[tool] in command:
            alive.add(int(pid))
    return alive


def update_sessions(tool, data, now):
    alive = live_pids(tool, {session["pid"] for session in data["sessions"]})
    for session in data["sessions"]:
        if session["pid"] in alive:
            session["seen"] = now
    data["sessions"] = [session for session in data["sessions"]
                        if now - session["seen"] < SESSION_RETENTION_SECONDS]
    return alive


def touch(tool, pid, now=None):
    """Mark a recorded session as seen now; called when its wrapper exits."""
    now = time.time() if now is None else now
    with state(tool) as data:
        for session in data["sessions"]:
            if session["pid"] == pid:
                session["seen"] = now


def local_window(data, name, now):
    """Estimate a five-hour window from locally recorded launches and warm-ups."""
    events = [session["started"] for session in data["sessions"] if session["profile"] == name]
    if data["warmups"].get(name, {}).get("status") == 0:
        events.append(data["warmups"][name]["at"])
    start = None
    for event in sorted(events):
        if start is None or event >= start + LOCAL_WINDOW_MINUTES * 60:
            start = event
    resets = start + LOCAL_WINDOW_MINUTES * 60 if start is not None else None
    return {"minutes": LOCAL_WINDOW_MINUTES, "used": None,
            "resets": resets if resets is not None and resets > now else None, "estimated": True}


def windows_for(tool, data, name, now):
    reading = data["usage"].get(name, {})
    if reading.get("windows"):
        return [dict(window, fetched=reading["fetched"]) for window in reading["windows"]]
    return [local_window(data, name, now)]


def is_started(window, now):
    # A cached reading is judged at its fetch time, when a not-yet-started reset sat one window away.
    reference = window.get("fetched", now)
    return (window["resets"] is not None and window["resets"] > now
            and window["resets"] - reference < window["minutes"] * 60 - IDLE_WINDOW_SLACK_SECONDS)


def blocked_until(windows, now):
    """Return when an over-limit account becomes usable again, or None when it is usable now."""
    times = [window["resets"] or now for window in windows
             if window["used"] is not None and window["used"] >= LIMIT_PERCENT
             and (window["resets"] is None or window["resets"] > now)]
    return max(times) if times else None


def resumed_profile(tool, data, profiles, cwd, arguments):
    """Return the profile that ran the session being resumed, if the arguments resume one."""
    session_id = None
    resuming = False
    if tool == "codex":
        import codex_account_provider

        positional = []
        index = 0
        while index < len(arguments) and arguments[index] != "--":
            argument = arguments[index]
            if argument.startswith("-"):
                if argument in codex_account_provider.VALUE_OPTIONS or argument in ("-c", "--config"):
                    index += 1
            else:
                positional.append(argument)
            index += 1
        resuming = positional[:1] == ["resume"] or positional[:2] == ["exec", "resume"]
        if resuming:
            rest = positional[positional.index("resume") + 1:]
            session_id = rest[0] if rest and "--last" not in arguments else None
    else:
        flags = {"claude": ("-c", "--continue", "-r", "--resume"),
                 "agy": ("-c", "--continue", "-r", "--resume", "--conversation")}[tool]
        for index, argument in enumerate(arguments):
            option, _, value = argument.partition("=")
            if option in flags:
                resuming = True
                if option in ("-r", "--resume") and tool == "claude":
                    if value:
                        session_id = value
                    elif index + 1 < len(arguments) and not arguments[index + 1].startswith("-"):
                        session_id = arguments[index + 1]
    if not resuming:
        return None
    if session_id is not None and tool == "claude":
        best = None
        needle = f'"sessionId":"{session_id}"'
        for name in profiles:
            history = profile_home("claude", name) / "history.jsonl"
            if not history.is_file() or history.is_symlink():
                continue
            with history.open(errors="replace") as lines:
                for line in lines:
                    if needle in line.replace(" ", ""):
                        try:
                            stamp = json.loads(line).get("timestamp", 0)
                        except (json.JSONDecodeError, AttributeError):
                            continue
                        if best is None or stamp > best[0]:
                            best = (stamp, name)
        if best is not None:
            return best[1]
    if session_id is not None and tool == "codex" and re.fullmatch(r"[0-9A-Za-z-]+", session_id):
        # Codex keeps each conversation in its profile's CODEX_HOME, so only that profile can resume it.
        for name in profiles:
            if next((profile_home("codex", name) / "sessions").glob(f"*/*/*/rollout-*{session_id}.jsonl"), None):
                return name
    here = [session for session in data["sessions"] if session["cwd"] == cwd and session["profile"] in profiles]
    return max(here, key=lambda session: session["seen"])["profile"] if here else None


def rank(windows, index):
    """Spend the quota that expires first: earliest reset of the longest window, then the shorter one.

    Measured readings rank before local estimates, which cannot see weekly usage.
    """
    ordered = sorted(windows, key=lambda window: -window["minutes"])
    longest, shortest = (window["resets"] if window["resets"] is not None else float("inf")
                         for window in (ordered[0], ordered[-1]))
    return any(window.get("estimated") for window in windows), longest, shortest, index


def choose(tool, profiles, data, cwd, arguments, now):
    windows = {name: windows_for(tool, data, name, now) for name in profiles}
    eligible = [name for name in profiles if blocked_until(windows[name], now) is None]
    previous = resumed_profile(tool, data, profiles, cwd, arguments)
    if previous in eligible:
        return previous, "resumed session"
    warm = [session for session in data["sessions"] if session["cwd"] == cwd
            and session["profile"] in eligible and now - session["seen"] < CACHE_AFFINITY_SECONDS]
    if warm:
        return max(warm, key=lambda session: session["seen"])["profile"], "prompt cache in this directory"
    if not eligible:
        name = min(profiles, key=lambda name: blocked_until(windows[name], now))
        return name, f"all profiles are at {LIMIT_PERCENT}%+; this one resets first"
    return min(eligible, key=lambda name: rank(windows[name], profiles.index(name))), "earliest reset with quota left"


def label(minutes):
    return f"{minutes // 1440}d" if minutes % 1440 == 0 else f"{minutes // 60}h" if minutes % 60 == 0 else f"{minutes}m"


def describe(windows, now):
    parts = []
    for window in windows:
        used = "?" if window["used"] is None else f"{window['used']:.0f}%"
        if not is_started(window, now):
            reset = "not started"
        else:
            reset = "resets " + datetime.fromtimestamp(window["resets"]).strftime("%m/%d %H:%M")
        estimated = " (estimated)" if window.get("estimated") else ""
        parts.append(f"{label(window['minutes'])} {used} {reset}{estimated}")
    return ", ".join(parts)


def select(tool, arguments, pid, cwd=None, now=None):
    """Pick and record a profile for a new launch; None means auto-selection is disabled."""
    config = load_config(tool)
    if config is None or not config["auto_select"]:
        return None
    cwd = cwd or os.getcwd()
    refresh_usage(tool, config["profiles"])
    now = time.time() if now is None else now
    with state(tool) as data:
        update_sessions(tool, data, now)
        name, reason = choose(tool, config["profiles"], data, cwd, arguments, now)
        if not NON_SESSION_ARGUMENTS.intersection(arguments[:1]):
            data["sessions"].append({"profile": name, "cwd": cwd, "pid": pid, "started": now, "seen": now})
        windows = windows_for(tool, data, name, now)
    print(f"{tool}-account: using {name} ({reason}; {describe(windows, now)})", file=sys.stderr)
    return name


def needs_warmup(tool, data, name, now):
    last = data["warmups"].get(name)
    if last is not None and now - last["at"] < WARMUP_MIN_INTERVAL_SECONDS:
        return False
    windows = windows_for(tool, data, name, now)
    return blocked_until(windows, now) is None and any(not is_started(window, now) for window in windows)


def warmup_command(tool, name):
    if tool == "claude":
        return ["bash", str(SCRIPTS / "claude_account.sh"), name, "-p", WARMUP_PROMPT, "--model", "haiku",
                "--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands", "--tools", ""]
    runner = [sys.executable, str(SCRIPTS / "agent_accounts.py"), tool, name]
    if tool == "codex":
        return runner + ["exec", "--skip-git-repo-check", "--ephemeral",
                         "-c", 'model_reasoning_effort="low"', WARMUP_PROMPT]
    return runner + ["-p", WARMUP_PROMPT, "--print-timeout", f"{WARMUP_TIMEOUT_SECONDS}s"]


def run_warmup(command, workdir):
    with subprocess.Popen(command, cwd=workdir, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, start_new_session=True) as process:
        try:
            _, stderr = process.communicate(timeout=WARMUP_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            # The account runners start the CLI as a grandchild; stop the whole group.
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            return "timeout", ""
    return process.returncode, (stderr.strip().splitlines() or [""])[-1]


def warmup(tool, config, dry_run=False, now=None):
    """Warm up idle profiles; returns the targets, or None when another warm-up is running."""
    with file_lock(account_directory(tool) / "warmup.lock", blocking=False) as acquired:
        if not acquired:
            return None
        return _warmup(tool, config, dry_run, now)


def _warmup(tool, config, dry_run, now):
    refresh_usage(tool, config["profiles"])
    now = time.time() if now is None else now
    with state(tool) as data:
        update_sessions(tool, data, now)
        targets = [name for name in config["profiles"] if needs_warmup(tool, data, name, now)]
    workdir = config_path().parent / "warmup"
    workdir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in targets:
        if dry_run:
            print(f"{tool}-account: would warm up {name}")
            continue
        status, detail = run_warmup(warmup_command(tool, name), workdir)
        with state(tool) as data:
            data["warmups"][name] = {"at": time.time(), "status": status}
            # The warm-up changed this profile's windows; read them again next time.
            data["usage"].pop(name, None)
        print(f"{tool}-account: warmed up {name}: {'ok' if status == 0 else f'failed ({status}) {detail}'}")
    return targets


def show_usage(tool, refresh):
    config = load_config(tool)
    if config is None:
        print(f"Usage tracking is off for {tool}. Add a [{tool}] section to {config_path()}.")
        return
    refresh_usage(tool, config["profiles"], max_age=0 if refresh else USAGE_MAX_AGE_SECONDS)
    now = time.time()
    with state(tool) as data:
        alive = update_sessions(tool, data, now)
        for name in config["profiles"]:
            reading = data["usage"].get(name, {})
            line = f"{name}\t{describe(windows_for(tool, data, name, now), now)}"
            if "error" in reading:
                line += f"\t[usage unavailable: {reading['error']}]"
            running = sum(1 for session in data["sessions"] if session["profile"] == name and session["pid"] in alive)
            if running:
                line += f"\t{running} running"
            print(line)
        name, reason = choose(tool, config["profiles"], data, os.getcwd(), [], now)
    print(f"Next launch in this directory: {name} ({reason})"
          + ("" if config["auto_select"] else "; auto_select is off"))


def tick():
    """Periodic job: refresh usage and warm up idle profiles for tools that opted in."""
    failed = False
    for tool in TOOLS:
        try:
            config = load_config(tool)
            if config is not None and config["warmup"]:
                warmup(tool, config)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            print(f"{tool}-account: {error}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


def main(arguments):
    usage = ("Usage: agent_account_usage.py tick\n"
             "       agent_account_usage.py {claude,codex,agy} usage [--refresh]\n"
             "       agent_account_usage.py {claude,codex,agy} warmup [--dry-run]\n"
             "       agent_account_usage.py {claude,codex,agy} select --pid PID -- [ARGS...]")
    if arguments == ["tick"]:
        return tick()
    if len(arguments) < 2 or arguments[0] not in TOOLS:
        print(usage, file=sys.stderr)
        return 2
    tool, command, *rest = arguments
    if command == "usage" and rest in ([], ["--refresh"]):
        show_usage(tool, refresh=bool(rest))
    elif command == "warmup" and rest in ([], ["--dry-run"]):
        config = load_config(tool)
        if config is None:
            raise ValueError(f"usage tracking is off for {tool}; add a [{tool}] section to {config_path()}")
        targets = warmup(tool, config, dry_run=bool(rest))
        if targets is None:
            print(f"{tool}-account: another warm-up is running")
        elif not targets:
            print(f"{tool}-account: every profile already has a running window")
    elif command == "select" and len(rest) >= 3 and rest[0] == "--pid" and rest[2] == "--":
        name = select(tool, rest[3:], int(rest[1]))
        if name is not None:
            print(name)
    elif command == "touch" and len(rest) == 2 and rest[0] == "--pid":
        touch(tool, int(rest[1]))
    else:
        print(usage, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"ERROR: {error}")
