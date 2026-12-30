"""Merge the dotfiles-owned parts of Pi and Muse settings."""

import json
import os
import shlex
import sys
import tempfile
from pathlib import Path


def is_managed_hook(hook, destination, shared_hooks):
    command = hook.get("command")
    if not isinstance(command, str):
        return False
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    if words and words[0] in ("bash", "sh", "zsh", "/bin/bash", "/bin/sh", "/bin/zsh"):
        words = words[1:]
    if len(words) != 1:
        return False
    script = words[0].replace(
        "${XDG_CONFIG_HOME:-$HOME/.config}", str(destination.parent)
    )
    path = Path(os.path.expanduser(os.path.expandvars(script)))
    if path.parent != destination / "hooks":
        return False
    # Retired hooks can outlive their links. A user's own script in this directory is still theirs.
    if path.is_symlink():
        return path.resolve().parent == shared_hooks
    return not path.exists()


def merge_hooks(current, managed, destination, shared_hooks):
    result = {}
    for event in {**current, **managed}:
        owned = managed.get(event, [])
        kept = []
        for entry in current.get(event, []):
            if entry in owned:
                continue
            hooks = entry.get("hooks", [])
            remaining = [
                hook for hook in hooks if not is_managed_hook(hook, destination, shared_hooks)
            ]
            if not hooks:
                kept.append(entry)
            elif remaining:
                kept.append({**entry, "hooks": remaining})
        result[event] = kept + owned
    return result


def merge_config(source, target, label, merge_key):
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise SystemExit(f"ERROR: {label} runtime config must be a regular file: {target}")
    current = json.loads(target.read_text()) if target.exists() else {}
    managed = json.loads((source / target.name).read_text())
    if not isinstance(current, dict) or not isinstance(managed, dict):
        raise SystemExit(f"ERROR: {label} runtime config must contain an object: {target}")
    if (
        "schema_version" in managed
        and "schema_version" in current
        and current["schema_version"] != managed["schema_version"]
    ):
        raise SystemExit(
            f"ERROR: {label} schema_version is not {managed['schema_version']}; "
            f"update the managed settings first: {target}"
        )
    merged = {**current, **managed}
    if merge_key:
        servers = current.get(merge_key, {})
        if not isinstance(servers, dict):
            raise SystemExit(f"ERROR: {label} {merge_key} must contain an object: {target}")
        merged[merge_key] = {**servers, **managed[merge_key]}
    if "hooks" in managed:
        hooks = current.get("hooks", {})
        if not isinstance(hooks, dict):
            raise SystemExit(f"ERROR: {label} hooks must contain an object: {target}")
        shared_hooks = (source.parents[1] / "hooks").resolve()
        merged["hooks"] = merge_hooks(hooks, managed["hooks"], target.parent, shared_hooks)
    return json.dumps(merged, ensure_ascii=False, indent=2) + "\n"


def main():
    mode, source, destination, label, *files = sys.argv[1:]
    if mode not in {"check", "preview", "write"}:
        raise SystemExit(f"ERROR: unknown runtime config mode: {mode}")
    source, destination = Path(source), Path(destination)
    updates = {}
    for spec in files:
        name, _, merge_key = spec.partition(":")
        target = destination / name
        updates[target] = merge_config(source, target, label, merge_key)
    if mode == "check":
        return
    for target, text in updates.items():
        if mode == "preview":
            print(f"merge managed {label} settings, preserving other fields: {target}")
            continue
        if target.exists() and target.read_text() == text:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".dotfiles-", dir=target.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                stream.write(text)
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
