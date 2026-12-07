"""Run DeepSeek Harness with a private home holding one ChatGPT or Claude subscription login."""

from pathlib import Path
import signal
import subprocess

import pi_ai_credentials as credentials
from agent_account_settings import local_acp_instance

BASE = Path.home() / ".dsh"
CREDENTIALS = ".credentials.yaml"
PREFIX = "llm-pi-ai/"


def environment(home: Path) -> dict[str, str]:
    return credentials.environment("DSH_HOME", home, {"DEEPSEEK_API_KEY"})


def prepare(home: Path) -> None:
    credentials.share_base(BASE, home, CREDENTIALS)


def login(home: Path) -> None:
    prepare(home)
    print("In the web UI, open Settings and sign in to ChatGPT or Claude, then press Ctrl-C here")
    with subprocess.Popen(["dsh", "web"], env=environment(home)) as child:
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            child.wait()
        finally:
            signal.signal(signal.SIGINT, previous)


def identity(home: Path) -> str | None:
    text = credentials.read_limited(home / CREDENTIALS)
    if text is None:
        return None
    try:
        import yaml
    except ImportError:
        raise ValueError("PyYAML is required to read DeepSeek Harness credentials") from None
    try:
        stored = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    records = stored.get("records") if isinstance(stored, dict) else None
    if not isinstance(records, dict):
        return None
    models = {
        key.removeprefix(PREFIX): record.get("payload") if isinstance(record, dict) else None
        for key, record in records.items() if isinstance(key, str) and key.startswith(PREFIX)
    }
    return credentials.subscription_identity(models, home)


def launch_arguments(home: Path, arguments: list[str]) -> list[str]:
    prepare(home)
    return arguments


def t3_instance(name: str, home: Path, directory: Path) -> dict:
    return local_acp_instance("DeepSeek Harness", "dsh", name, directory, "--profile", "acp")
