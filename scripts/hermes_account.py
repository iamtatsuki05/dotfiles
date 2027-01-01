"""Add subscription logins to Hermes Agent's own credential pool and expose Hermes to T3 Code."""

import contextlib
import subprocess

from agent_account_settings import update_t3

PROVIDERS = {"openai-codex", "anthropic"}
USAGE = "Usage: hermes-account auth-login LABEL openai-codex|anthropic | auth-login google-ai-ultra | list"
T3_KEY = "hermes-account"
T3_INSTANCE = {
    "driver": "acpRegistry", "displayName": "Hermes",
    "config": {"source": "local", "commandPath": "hermes", "commandArgs": ["acp"]},
}


def sync_t3(directory):
    def configure(instances):
        instance = instances.setdefault(T3_KEY, {**T3_INSTANCE, "config": dict(T3_INSTANCE["config"]), "enabled": True})
        if instance.get("driver") != T3_INSTANCE["driver"] or any(
                instance.get("config", {}).get(k) != v for k, v in T3_INSTANCE["config"].items()):
            raise ValueError(f"conflicting T3 provider: {T3_KEY}")

    with contextlib.ExitStack() as stack, contextlib.ExitStack() as undo:
        update_t3(stack, undo, directory, configure)
        undo.pop_all()


def main(arguments, directory, validate_name):
    if len(arguments) == 3 and arguments[0] == "auth-login":
        _, label, provider = arguments
        if provider not in PROVIDERS:
            raise ValueError(USAGE)
        subprocess.run(["hermes", "auth", "add", provider, "--type", "oauth",
                        f"--label={validate_name(label)}"], check=True)
        sync_t3(directory)
    elif arguments == ["auth-login", "google-ai-ultra"]:
        # Google's plugin assigns its own account label.
        subprocess.run(["hermes", "auth", "add", "google-ai-ultra"], check=True)
    elif arguments == ["list"]:
        subprocess.run(["hermes", "auth", "list"], check=True)
        sync_t3(directory)
    elif arguments in ([], ["help"], ["--help"], ["-h"]):
        print(USAGE)
    else:
        raise ValueError(USAGE)
    return 0
