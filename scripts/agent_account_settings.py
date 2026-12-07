"""Atomic local settings updates shared by the CLI account managers."""

import fcntl
import json
import os
from pathlib import Path
import tempfile


def local_acp_instance(label, tool, name, directory, *arguments):
    script = Path(__file__).resolve().with_name("agent_accounts.py")
    return {
        "driver": "acpRegistry", "displayName": f"{label} ({name})",
        "config": {"source": "local", "commandPath": "python3",
                   "commandArgs": [str(script), tool, name, *arguments]},
        "environment": [{"name": "XDG_CONFIG_HOME", "value": str(directory.parent), "sensitive": False}],
    }


def stage_file(stack, path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as f:
        temporary = Path(f.name)
        stack.callback(temporary.unlink, missing_ok=True)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return temporary


def update_t3(stack, rollback, directory, configure):
    link = directory / "t3-settings.json"
    if not link.is_symlink():
        if link.exists():
            raise ValueError(f"expected a symlink to the T3 settings file at {link}")
        return
    path = link.resolve(strict=True)
    # All linked account managers serialize edits to this particular T3 settings directory.
    lock = os.open(path.parent / ".agent-account-sync.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    stack.callback(os.close, lock)
    fcntl.flock(lock, fcntl.LOCK_EX)
    original = path.read_bytes()
    settings = json.loads(original)
    configure(settings.setdefault("providerInstances", {}))
    if settings == json.loads(original):
        return
    updated = (json.dumps(settings, ensure_ascii=False, indent=2) + "\n").encode()
    temporary = stage_file(stack, path, updated)
    prior = stage_file(stack, path, original)

    def restore_settings():
        if path.read_bytes() != updated:
            raise ValueError("T3 settings changed again; retry the default switch")
        prior.replace(path)

    if path.read_bytes() != original:
        raise ValueError("T3 settings changed during the switch; retry the command")
    temporary.replace(path)
    rollback.callback(restore_settings)
