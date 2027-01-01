"""Single-shot Gemini Web Task commands for the existing Mac connector."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
from urllib.request import build_opener, ProxyHandler

from . import chrome
from .build import binary


COMMANDS = ("run", "models", "usage", "accounts", "login", "limit", "status", "chrome-setup")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(f"{message}; see {self.prog} --help")


def parse(argv):
    command = argv[0]
    examples = {
        "run": "gemini-task run --json < request.txt\n  gemini-task run --model neon --effort high 'Review the README'",
        "login": 'gemini-task login --chrome "Gemini Task On Mac 2"\n  gemini-task login --account work --chrome "My Mac" --user 1',
        "chrome-setup": "gemini-task chrome-setup",
        "limit": "gemini-task limit --account personal --parallel 1",
    }
    parser = Parser(prog=f"gemini-task {command}", allow_abbrev=False,
                    formatter_class=argparse.RawDescriptionHelpFormatter,
                    epilog="Examples:\n  " + examples.get(command, f"gemini-task {command} --json"))
    parser.add_argument("--json", action="store_true", help="Emit a single JSON object")
    if command not in ("accounts", "chrome-setup"):
        parser.add_argument("--account", default="personal", help="Local login name (default: personal)")
    if command == "run":
        parser.add_argument("prompt", nargs="?", help="Task instructions, or read stdin if omitted")
        parser.add_argument("--model", default="neon", help="Task model from gemini-task models (default: neon)")
        parser.add_argument("--effort", choices=("low", "medium", "high"), default="high",
                            help="Requested reasoning level (default: high)")
        parser.add_argument("--dry-run", action="store_true",
                            help="Check model, usage and linked app without sending the task")
    elif command == "login":
        method = parser.add_mutually_exclusive_group(required=True)
        method.add_argument("--chrome", metavar="APP", help="Link the active Chrome account to this exact Gemini app name")
        method.add_argument("--storage-state", type=Path, help="Import a dedicated Gemini-Web2API login file")
        parser.add_argument("--user", type=int, help="Google account index in Chrome (default: 0)")
        parser.add_argument("--email", help="Verify the expected Google account")
    elif command == "chrome-setup":
        parser.add_argument("--remove", action="store_true", help="Remove this CLI's native messaging registration")
    elif command == "limit":
        parser.add_argument("--parallel", required=True, type=int, help="Maximum concurrent local runs")
    return parser.parse_args(argv[1:], argparse.Namespace(command=command))


def bridge_running():
    lock = Path.home() / "Library/Caches/gemini-task/session.lock"
    if not lock.is_file():
        return False
    with lock.open() as f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def endpoint():
    if not bridge_running():
        raise ValueError("start gemini-task on this Mac first")
    data = json.loads(subprocess.check_output(["tailscale", "status", "--json"], timeout=10))
    host = data["Self"]["DNSName"].rstrip(".")
    if not host or data["BackendState"] != "Running":
        raise ValueError("connect Tailscale on this Mac")
    url = f"https://{host}/mcp"
    local = build_opener(ProxyHandler({}))
    with local.open("http://127.0.0.1:8020/.well-known/oauth-protected-resource", timeout=3) as response:
        if json.load(response).get("resource") != url:
            raise ValueError("MCP endpoint mismatch; check the running bridge")
    return url


def parallel(profile):
    path = profile / "parallel"
    return int(path.read_text()) if path.exists() else 1


@contextmanager
def slot(profile):
    # Holding a shared lock keeps the slot count stable while a task is in flight.
    with (profile / "limits.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_SH | fcntl.LOCK_NB)
        for index in range(parallel(profile)):
            with (profile / f"slot-{index}").open("a") as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                yield guard.fileno(), f.fileno()
                return
        raise ValueError(f"account busy: {profile.name}")


def status(profile):
    running = 0
    cap = parallel(profile)
    for i in range(cap):
        path = profile / f"slot-{i}"
        if path.exists():
            with path.open() as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    running += 1
    return {"parallel": cap, "running": running}


def request(data, locks=()):
    # Keep the slot in the child even if the invoking agent kills the parent.
    with subprocess.Popen([str(binary())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, pass_fds=locks) as child:
        def forward(signum, frame):
            child.terminate()

        previous = {s: signal.signal(s, forward) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        try:
            output, _ = child.communicate(json.dumps(data))
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
    if child.returncode or not output:
        return {"status": "outcome_unknown", "error": "client stopped; check Gemini Web before retrying"}
    return json.loads(output)


def login(profile, source, email=None):
    state = json.loads(source.expanduser().read_text())
    if not isinstance(state, dict) or not isinstance(state.get("cookies"), list):
        raise ValueError("invalid storage state")
    metadata = state.get("geminiWeb2api", {})
    if not isinstance(metadata, dict) or metadata.get("disabled") or metadata.get("proxy"):
        raise ValueError("invalid, disabled or proxied profile")
    expected = email or metadata.get("email")
    if not isinstance(expected, str) or not expected.strip():
        raise ValueError("provide --email to verify the Google account")
    if email and metadata.get("email") and email.lower() != str(metadata["email"]).lower():
        raise ValueError("email conflicts with the account in the login file")
    cookies = [c for c in state["cookies"] if isinstance(c, dict) and
               str(c.get("domain", "")).lstrip(".") in ("google.com", "gemini.google.com")]
    if not cookies:
        raise ValueError("no Gemini session in the login file")
    account = {"email": expected, "authUser": metadata.get("authUser", 0)}
    profile.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=profile) as tmp:
        staged = Path(tmp) / "storage-state.json"
        staged.write_text(json.dumps({"cookies": cookies, "geminiWeb2api": account}))
        staged.chmod(0o600)
        result = request({"command": "models", "state": str(staged)})
        if "error" in result:
            return result
        with (profile / "limits.lock").open("a") as guard:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            staged.replace(profile / "storage-state.json")
        return {"status": "signed_in"}


def chrome_login(profile, link, args):
    binding = {"app": args.chrome, "user": args.user or 0}
    result = chrome.request({**binding, "command": "login", "endpoint": endpoint()})
    if "error" in result:
        return result
    identity = result.get("identity", "")
    if not re.fullmatch("[a-f0-9]{64}", identity):
        raise ValueError("Chrome did not report an active account")
    if args.email and hashlib.sha256(args.email.strip().lower().encode()).hexdigest() != identity:
        raise ValueError("Chrome account does not match --email")
    profile.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (profile / "limits.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with tempfile.NamedTemporaryFile(dir=profile, mode="w", delete=False) as tmp:
            json.dump({**binding, "identity": identity}, tmp)
        Path(tmp.name).replace(link)
    return {"status": "signed_in", "backend": "chrome", "app": args.chrome}


def dispatch(args):
    root = Path.home() / ".config/gemini-task/accounts"
    if args.command == "chrome-setup":
        return chrome.setup(args.remove)
    if args.command == "accounts":
        return {"accounts": sorted({file.parent.name for name in ("storage-state.json", "chrome.json")
                                    for file in root.glob("*/" + name)})}
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.account):
        raise ValueError("invalid account name")
    profile = root / args.account
    state = profile / "storage-state.json"
    link = profile / "chrome.json"
    if any(path.is_symlink() for path in (root, profile, state, link)):
        raise ValueError("account paths cannot be symlinks")
    if state.exists() and link.exists():
        raise ValueError("ambiguous account: both Chrome and storage state are configured")
    if args.command == "login":
        if args.chrome is not None:
            if state.exists() or not args.chrome.strip() or (args.user is not None and args.user < 0):
                raise ValueError("use an unused profile, an exact app name and a non-negative Chrome user index")
            return chrome_login(profile, link, args)
        if link.exists() or args.user is not None:
            raise ValueError("use a different profile for --storage-state, without --user")
        return login(profile, args.storage_state, args.email)
    use_chrome = link.is_file()
    if use_chrome:
        state = link
    if args.command == "status":
        info = {**status(profile), "configured": state.is_file(), "bridge_running": bridge_running()}
        if use_chrome:
            info.update(backend="chrome", **chrome.status())
        return info
    if not state.is_file():
        raise ValueError(f"sign in first: gemini-task login --account {args.account} --chrome APP or --storage-state FILE")
    if stat.S_IMODE(state.stat().st_mode) & 0o077:
        raise ValueError(f"{state.name} must be private (0600)")
    if args.command == "limit":
        if args.parallel < 1:
            raise ValueError("--parallel must be positive")
        with (profile / "limits.lock").open("a") as guard:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with tempfile.NamedTemporaryFile(dir=profile, mode="w", delete=False) as tmp:
                tmp.write(str(args.parallel))
            Path(tmp.name).replace(profile / "parallel")
        return status(profile)
    data = json.loads(link.read_text()) if use_chrome else {"state": str(state)}
    data["command"] = args.command
    if args.command != "run":
        return chrome.request(data) if use_chrome else request(data)
    prompt = args.prompt
    if prompt is None:
        prompt = "" if args.dry_run or sys.stdin.isatty() else sys.stdin.read()
    if not args.dry_run and not prompt.strip():
        raise ValueError("provide a prompt or pipe stdin to gemini-task run")
    if use_chrome and not args.dry_run:
        current = chrome.status()
        if current.get("reload_required"):
            raise ValueError("reload Gemini Task on Mac · CLI before submitting; check earlier runs in Gemini history")
        if not current["connected"]:
            raise ValueError(current["error"])
    with slot(profile) as locks:
        data.update(model=args.model.lower(), effort=args.effort, dry_run=args.dry_run,
                    endpoint=endpoint(), prompt="" if args.dry_run else prompt)
        result = chrome.request(data, locks) if use_chrome else request(data, locks)
    return {**result, "model": data["model"], "effort": args.effort}


def main(argv):
    os.umask(0o077)
    try:
        args = parse(argv)
        result = dispatch(args)
        if hasattr(args, "account"):
            result["account"] = args.account
    except BlockingIOError:
        result = {"error": "account is busy; retry after active runs finish"}
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result = {"error": str(error)}
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print("gemini-task:", result["error"], file=sys.stderr)
    elif "text" in result:
        print(f"Reported: {result.get('reported_model', 'unknown')} ({result['verification']})", file=sys.stderr)
        print(result["text"])
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return int("error" in result)
