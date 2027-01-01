"""Run Pi with a private agent directory holding one subscription login."""

import hashlib
import json
from pathlib import Path
import subprocess

import pi_ai_credentials as credentials

BASE = Path.home() / ".pi/agent"
BLOCKED_OPTIONS = {"--api-key"}
GOOGLE_PLAN = "google-ai-ultra"


def environment(home: Path, *, signing_in: bool = False) -> dict[str, str]:
    env = credentials.environment("PI_CODING_AGENT_DIR", home, {"GOOGLE_API_KEY", "GEMINI_API_KEY"})
    # The Ultra pilot excludes proxies. The chosen provider isn't known until /login completes.
    if signing_in or GOOGLE_PLAN in stored_credentials(home):
        env["BILI_NATIVE_PI"] = "0"
        env.pop("BILI_PROVIDER_REWRITES", None)
    return env


def prepare(home: Path) -> None:
    credentials.share_base(BASE, home, "auth.json", copied=("settings.json",))


def login(home: Path) -> None:
    prepare(home)
    print("Run /login, choose ChatGPT, Claude or Google AI Ultra plan, select a model with /model, then /quit")
    subprocess.run(["pi"], env=environment(home, signing_in=True), check=True)


def stored_credentials(home: Path) -> dict:
    text = credentials.read_limited(home / "auth.json")
    if text is None:
        return {}
    try:
        stored = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return stored if isinstance(stored, dict) else {}


def identity(home: Path) -> str | None:
    stored = stored_credentials(home)
    if GOOGLE_PLAN not in stored:
        return credentials.subscription_identity(stored, home)
    if len(stored) != 1:
        raise ValueError(credentials.SUBSCRIPTION_MESSAGE)
    login = stored[GOOGLE_PLAN]
    if not isinstance(login, dict) or login.get("type") != "oauth":
        raise ValueError("Google AI Ultra requires a Pi OAuth login")
    key = login.get("dpopKey")
    if not isinstance(key, dict) or key.get("kty") != "EC" or key.get("crv") != "P-256":
        return None
    if not all(isinstance(value, str) and value.strip() for value in (
            login.get("access"), login.get("refresh"), key.get("x"), key.get("y"), key.get("d"))):
        return None
    if type(login.get("expires")) not in (int, float):
        return None
    # Pi discards Google's subject. Pin the device-bound grant, which survives access-token refresh.
    grant = json.dumps([GOOGLE_PLAN, login["refresh"], key["x"], key["y"]])
    return hashlib.sha256(grant.encode()).hexdigest()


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


def sync_t3_environment(instance: dict, environment: list, home: Path, enabled: bool) -> None:
    # T3 starts Pi directly. Billion Context reads explicit rewrites separately from proxy startup.
    direct = [
        *environment,
        {"name": "BILI_NATIVE_PI", "value": "0", "sensitive": False},
        {"name": "BILI_PROVIDER_REWRITES", "value": "{}", "sensitive": False},
    ]
    if instance.get("environment") not in (environment, direct):
        raise ValueError(f"conflicting T3 environment for Pi profile {home.parent.name}")
    if enabled:
        instance["environment"] = direct if GOOGLE_PLAN in stored_credentials(home) else environment
