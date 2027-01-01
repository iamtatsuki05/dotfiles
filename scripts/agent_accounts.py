"""Named, isolated CLI logins for Codex, Antigravity, Pi and DeepSeek Harness, plus the Hermes credential pool."""

import contextlib
import fcntl
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys

from agent_account_settings import stage_file, update_t3


def validate_name(name):
    if (not re.fullmatch(r"[a-z0-9_][a-z0-9_.-]*", name)
            or name in {"help", "default", "list", "run-default", "auth-login", "usage", "warmup"}):
        raise ValueError(f"invalid or reserved profile name: {name}")
    return name


@contextlib.contextmanager
def locked(path, mode):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, mode)
        yield
    except BlockingIOError:
        raise ValueError("profile is in use; finish its running session and retry") from None
    finally:
        os.close(fd)


def write_private(path, value):
    with contextlib.ExitStack() as stack:
        stage_file(stack, path, value.encode()).replace(path)


class Accounts:
    def __init__(self, tool, adapter, directory):
        if not directory.is_absolute() or directory.is_symlink():
            raise ValueError("account configuration directory must be an absolute, non-symlink path")
        self.tool = tool
        self.adapter = adapter
        self.directory = directory
        self.store = directory / "accounts"
        self.state = directory / "default.json"

    @contextlib.contextmanager
    def profile(self, name, *, register=False):
        root = self.store / validate_name(name)
        home = root / "home"
        for path in (self.store, root, home, root / "identity"):
            if path.is_symlink():
                raise ValueError("profile directories and identity files must not be symlinks")
        if register:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            for path in (self.store, root, home):
                path.mkdir(mode=0o700, exist_ok=True)
        elif not (root / "identity").is_file() or not home.is_dir():
            raise ValueError(f"unknown profile: {name}")
        mode = fcntl.LOCK_EX if register else fcntl.LOCK_SH
        with locked(root, mode | fcntl.LOCK_NB):
            yield home

    def default_state(self):
        if self.state.is_symlink():
            raise ValueError("default.json must not be a symlink")
        try:
            record = json.loads(self.state.read_text())
        except FileNotFoundError:
            return {}
        validate_name(record["profile"])
        return record

    def selected(self):
        return self.default_state().get("profile")

    def matches(self, home):
        identity = self.adapter.identity(home)
        return bool(identity) and identity == (home.parent / "identity").read_text().strip()

    def check_codex_instance(self, instance, home):
        if instance["driver"] != "codex":
            raise ValueError("conflicting T3 Codex driver")
        for variable in instance.get("environment", []):
            if variable["name"] == "CODEX_HOME" or variable["name"] in self.adapter.AUTH_ENVIRONMENT:
                raise ValueError("T3 instance has conflicting credential or home environment overrides")
        arguments = instance.get("config", {}).get("launchArgs")
        if arguments:
            self.adapter.launch_arguments(home, shlex.split(arguments))

    def sync_named(self, name, home, enabled):
        link = self.directory / "t3-settings.json"
        if not (link.is_symlink() or link.exists()):
            return
        key = f"{self.tool}-account-" + hashlib.sha256(os.fsencode(home)).hexdigest()[:32]
        if self.tool == "codex":
            description = {"driver": "codex", "displayName": f"Codex ({name})", "config": self.adapter.t3_config(home)}
        else:
            description = self.adapter.t3_instance(name, home, self.directory)
        driver, routing, environment = description["driver"], description["config"], description.get("environment")

        def configure(instances):
            instance = instances.setdefault(key, {**description, "config": routing.copy()})
            if instance["driver"] != driver or any(instance["config"].get(k) != v for k, v in routing.items()):
                raise ValueError(f"conflicting T3 provider for {name}: {key}")
            if environment is not None:
                if self.tool == "pi":
                    self.adapter.sync_t3_environment(instance, environment, home, enabled)
                elif instance.get("environment") != environment:
                    raise ValueError(f"conflicting T3 environment for {name}: {key}")
                instance["enabled"] = enabled
                return
            if enabled:
                if instance["config"].get("shadowHomePath"):
                    raise ValueError(f"T3 provider for {name} has a conflicting shadow home")
                self.check_codex_instance(instance, home)
            instance["enabled"] = enabled
            state = self.default_state()
            if state.get("profile") == name and "previous" in state:
                provider = instances["codex"]
                if provider.get("config", {}).get("homePath") == str(home):
                    provider["enabled"] = enabled

        with locked(self.directory, fcntl.LOCK_EX), contextlib.ExitStack() as stack, contextlib.ExitStack() as undo:
            update_t3(stack, undo, self.directory, configure)
            undo.pop_all()

    def login(self, name, replace=False):
        with self.profile(name, register=True) as home:
            identity_path = home.parent / "identity"
            previous = identity_path.read_text().strip() if identity_path.exists() else None
            if replace and (not previous or input(f"Type {name} to replace its registered account: ") != name):
                raise ValueError("replacement cancelled")
            self.adapter.prepare(home)
            if previous:
                self.sync_named(name, home, False)
            self.adapter.login(home)
            identity = self.adapter.identity(home)
            if not identity:
                raise ValueError("could not confirm a signed-in account in this profile")
            if previous and identity != previous and not replace:
                raise ValueError("login identity changed; use auth-login PROFILE --replace to replace it explicitly")
            write_private(identity_path, identity + "\n")
            self.sync_named(name, home, True)
            print(f"Registered {self.tool} profile: {name}")

    def list_profiles(self):
        if self.store.is_symlink():
            raise ValueError("accounts directory must not be a symlink")
        found = False
        for path in sorted(self.store.glob("*/identity")):
            name = path.parent.name
            with self.profile(name) as home:
                try:
                    enabled = self.matches(home)
                    status = "logged in" if enabled else "login required"
                except ValueError as error:
                    enabled, status = False, f"error: {error}"
                self.sync_named(name, home, enabled)
                print(f"{name}\t{status}")
                found = True
        if not found:
            print(f"No registered profiles. Run: {self.tool}-account auth-login PROFILE")

    def configure_default(self, instances, home, old, record):
        saved = old.get("previous")
        if home:
            routing = dict(self.adapter.t3_config(home), shadowHomePath="")
            was_missing = "codex" not in instances
            instance = instances.setdefault("codex", {"driver": "codex"})
            self.check_codex_instance(instance, home)
            had_config = "config" in instance
            config = instance.setdefault("config", {})
            record["previous"] = saved if saved is not None else {
                "missing": was_missing,
                "hadConfig": had_config,
                "config": {k: config[k] for k in routing if k in config},
                "state": {k: instance[k] for k in ("enabled",) if k in instance},
            }
            config.update(routing)
            instance["enabled"] = True
        elif saved is not None:
            instance = instances["codex"]
            config = instance["config"]
            if config.get("homePath") != str(self.store / old["profile"] / "home"):
                raise ValueError("T3 Codex home changed outside the account manager; review its settings before clearing")
            for k in ("setupMode", "homePath", "shadowHomePath"):
                config.pop(k, None)
            config.update(saved["config"])
            if not config and not saved["hadConfig"]:
                del instance["config"]
            instance.pop("enabled", None)
            instance.update(saved["state"])
            if saved["missing"] and instance == {"driver": "codex"}:
                del instances["codex"]

    def select(self, name):
        if name is None and not self.directory.exists():
            return
        with contextlib.ExitStack() as stack:
            home = stack.enter_context(self.profile(name)) if name is not None else None
            if home and not self.matches(home):
                raise ValueError(f"login required: {name}")
            stack.enter_context(locked(self.directory, fcntl.LOCK_EX))
            old = self.default_state()
            if not old and name is None:
                return
            record = {"profile": name}
            with contextlib.ExitStack() as undo:
                if self.tool == "codex":
                    update_t3(stack, undo, self.directory,
                              lambda instances: self.configure_default(instances, home, old, record))
                if home:
                    write_private(self.state, json.dumps(record) + "\n")
                else:
                    self.state.unlink(missing_ok=True)
                undo.pop_all()

    def run(self, name, arguments):
        if name is None:
            return os.execvp(self.tool, [self.tool, *arguments])
        with self.profile(name) as home:
            if not self.matches(home):
                raise ValueError(f"login required: {name}")
            command = [self.tool, *self.adapter.launch_arguments(home, arguments)]
            with subprocess.Popen(command, env=self.adapter.environment(home)) as child:
                # The terminal delivers interrupts to both processes. Let the CLI handle cancellation.
                with contextlib.ExitStack() as handlers:
                    for sig in (signal.SIGINT, signal.SIGQUIT, signal.SIGHUP, signal.SIGTERM):
                        handler = signal.SIG_IGN if sig in (signal.SIGINT, signal.SIGQUIT) else (
                            lambda signum, frame: child.send_signal(signum)
                        )
                        handlers.callback(signal.signal, sig, signal.signal(sig, handler))
                    status = child.wait()
            return status if status >= 0 else 128 - status


def main(tool, arguments):
    if tool not in ("agy", "codex", "dsh", "hermes", "pi"):
        raise ValueError("expected agy, codex, dsh, hermes or pi")
    if tool != "hermes" and (not arguments or arguments[0] in ("help", "--help", "-h")):
        usage = " | usage [--refresh] | warmup [--dry-run]" if tool in ("codex", "agy") else ""
        print(f"Usage: {tool}-account auth-login PROFILE [--replace] | list | default [PROFILE|--clear]{usage} | PROFILE [ARGS...]")
        return 0
    if sys.version_info < (3, 11):
        raise ValueError(f"{tool}-account requires Python 3.11 or later")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    if tool == "hermes":
        return importlib.import_module("hermes_account").main(arguments, config / "hermes-account", validate_name)
    accounts = Accounts(tool, importlib.import_module(f"{tool}_account_provider"), config / f"{tool}-account")
    cmd, *args = arguments
    if cmd == "auth-login" and (len(args) == 1 or len(args) == 2 and args[1] == "--replace"):
        accounts.login(args[0], replace=len(args) == 2)
    elif cmd == "list" and not args:
        accounts.list_profiles()
    elif cmd == "default" and len(args) <= 1:
        if args:
            accounts.select(None if args[0] == "--clear" else args[0])
        print(accounts.selected() or "No default profile selected (native login).")
    elif cmd in ("usage", "warmup") and tool in ("codex", "agy"):
        return importlib.import_module("agent_account_usage").main([tool, *arguments])
    elif cmd == "run-default":
        if tool not in ("codex", "agy"):
            return accounts.run(accounts.selected(), args)
        usage = importlib.import_module("agent_account_usage")
        chosen = usage.select(tool, args, os.getpid())
        if chosen is None:
            return accounts.run(accounts.selected(), args)
        status = accounts.run(chosen, args)
        try:
            usage.touch(tool, os.getpid())
        except (ValueError, OSError) as error:
            print(f"WARNING: could not record the session end: {error}", file=sys.stderr)
        return status
    else:
        return accounts.run(validate_name(cmd), args)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1], sys.argv[2:]))
    except (ValueError, OSError, KeyError, TypeError, EOFError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"ERROR: {error}")
