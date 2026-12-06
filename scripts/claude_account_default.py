"""Persist the shell default and synchronize linked T3 Claude providers."""

import fcntl
import hashlib
import os
import sys
from contextlib import ExitStack
from functools import partial
from pathlib import Path

from agent_account_settings import stage_file, update_t3


def configure_default(instances, directory, profile):
    provider = instances["claudeAgent"]
    if provider.get("driver") != "claudeAgent":
        raise ValueError("T3 claudeAgent instance has a different driver")
    config = provider.get("config", {})
    if not isinstance(config, dict):
        raise ValueError("invalid T3 Claude provider config")
    if profile is None:
        config.pop("homePath", None)
    else:
        provider.setdefault("config", {})["homePath"] = str(directory / "accounts" / profile)


def configure_profile(instances, directory, profile, enabled):
    home = str(directory / "accounts" / profile)
    # T3 IDs accept 64 ASCII slug characters; profile names also allow dots.
    instance_id = "claude-account-" + hashlib.sha256(os.fsencode(home)).hexdigest()[:32]
    if instance_id not in instances:
        instances[instance_id] = {
            "driver": "claudeAgent",
            "displayName": f"Claude ({profile})",
            "config": {"homePath": home},
        }
    instance = instances[instance_id]
    if instance["driver"] != "claudeAgent" or instance["config"]["homePath"] != home:
        raise ValueError(f"conflicting T3 provider for {profile}: {instance_id}")
    instance["enabled"] = enabled


def persist(directory, command, profile):
    if command == "default" and profile is None and not directory.exists():
        return
    # Serialize profile switches, including clear, across both destinations.
    lock_fd = os.open(directory, os.O_RDONLY)
    with ExitStack() as stack, ExitStack() as rollback:
        stack.callback(os.close, lock_fd)
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        if command == "default":
            path = directory / "default-profile"
            if path.is_dir():
                raise ValueError(f"expected a default profile file at {path}")
            pending = stage_file(stack, path, (profile + "\n").encode()) if profile else None
            configure = partial(configure_default, directory=directory, profile=profile)
            update_t3(stack, rollback, directory, configure)
            if pending is None:
                path.unlink(missing_ok=True)
            else:
                pending.replace(path)
        else:
            configure = partial(
                configure_profile, directory=directory, profile=profile, enabled=command == "enable-profile"
            )
            update_t3(stack, rollback, directory, configure)
        rollback.pop_all()


if __name__ == "__main__":
    directory, command, selection = sys.argv[1:]
    try:
        if command not in {"default", "enable-profile", "disable-profile"}:
            raise ValueError(f"unknown command: {command}")
        persist(Path(directory), command, None if selection == "--clear" else selection)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as error:
        sys.exit(f"ERROR: could not update Claude account settings: {error}")
