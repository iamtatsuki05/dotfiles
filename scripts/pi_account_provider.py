"""Run Pi with a private agent directory holding one ChatGPT or Claude subscription login."""

import json
from pathlib import Path
import subprocess

import pi_ai_credentials as credentials

BASE = Path.home() / ".pi/agent"
BLOCKED_OPTIONS = {"--api-key"}


def environment(home: Path) -> dict[str, str]:
    return credentials.environment("PI_CODING_AGENT_DIR", home, set())


def prepare(home: Path) -> None:
    credentials.share_base(BASE, home, "auth.json", copied=("settings.json",))


def login(home: Path) -> None:
    prepare(home)
    print("Run /login, choose ChatGPT or Claude, then /quit")
    subprocess.run(["pi"], env=environment(home), check=True)


def identity(home: Path) -> str | None:
    text = credentials.read_limited(home / "auth.json")
    if text is None:
        return None
    try:
        stored = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(stored, dict):
        return None
    return credentials.subscription_identity(stored, home)


def launch_arguments(home: Path, arguments: list[str]) -> list[str]:
    prepare(home)
    for argument in arguments:
        if argument.split("=", 1)[0] in BLOCKED_OPTIONS:
            raise ValueError(f"{argument.split('=', 1)[0]} is not supported by the isolated Pi profile runner")
    return arguments


def t3_instance(name: str, home: Path, directory: Path) -> dict:
    return {
        "driver": "pi", "displayName": f"Pi ({name})", "config": {},
        "environment": [{"name": "PI_CODING_AGENT_DIR", "value": str(home), "sensitive": False}],
    }
