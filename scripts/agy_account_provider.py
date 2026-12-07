"""Run Antigravity CLI with a private home and file-backed Google login."""

import hashlib
import json
import os
import re
from pathlib import Path
import subprocess

from agent_account_settings import local_acp_instance


def environment(home: Path) -> dict[str, str]:
    auth_keys = {
        "AGY_ADC_AUTH", "AGY_ACCOUNT", "AGY_CLI_CDE_AUTH_ACTION", "AGY_ACP_ENABLE_GATEWAY_AUTH",
        "AGY_ACP_ENABLE_OAUTH", "AGY_ACP_CCPA_PROJECT",
        "JETSKI_OAUTH_TOKEN", "JETSKI_TEST_GAIA_TOKEN", "JETSKI_APP_DATA_DIR",
        "ANTIGRAVITY_GEMINI_DIR", "ANTIGRAVITY_APP_DATA_DIR", "ANTIGRAVITY_PROJECT_ID",
        "GEMINI_HOME", "GEMINI_API_KEY", "GEMINI_DEFAULT_PROJECT",
        "GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_API_KEY", "GOOGLE_GEMINI_BASE_URL",
        "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_QUOTA_PROJECT",
        "GOOGLE_CLOUD_LOCATION", "GCLOUD_PROJECT", "CLOUDSDK_CONFIG", "CLOUDSDK_CORE_PROJECT",
    }
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in auth_keys and not key.startswith(("AGY_LLM_GATEWAY_", "AGY_CDE_"))
    }
    # agy 1.5.18's interactive CLI resolves auth from HOME, unlike its ACP flags.
    env.update({
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_STATE_HOME": str(home / ".local/state"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "AGY_CLI_FORCE_FILE_TOKEN_STORAGE": "1",
        "AGY_ACP_FORCE_FILE_STORAGE": "1",
        "AGY_CLI_DISABLE_AUTO_UPDATE": "true",
    })
    return env


def check_paths(home: Path) -> None:
    for path in (home, home / ".gemini", home / ".gemini/antigravity-cli",
                 home / ".gemini/antigravity-cli/antigravity-oauth-token"):
        if path.is_symlink():
            raise ValueError("Antigravity profile authentication paths must not be symlinks")


def require_cli() -> None:
    version = subprocess.check_output(["agy", "--version"], text=True).strip()
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if match is None or tuple(map(int, match.groups())) < (1, 5, 18):
        raise ValueError("Antigravity CLI 1.5.18 or later is required for isolated file storage")


def prepare(home: Path) -> None:
    check_paths(home)
    for path in (home / ".gemini", home / ".gemini/antigravity-cli"):
        path.mkdir(mode=0o700, exist_ok=True)
        path.chmod(0o700)


def login(home: Path) -> None:
    check_paths(home)
    require_cli()
    subprocess.run(
        ["agy", "acp", "--gemini-dir", str(home / ".gemini"),
         "--app-data-dir", "antigravity-cli", "--login"],
        env=environment(home),
        cwd=home,
        check=True,
    )


def identity(home: Path) -> str | None:
    check_paths(home)
    path = home / ".gemini/antigravity-cli/antigravity-oauth-token"
    try:
        if path.stat().st_size > 1024 * 1024:
            raise ValueError("Antigravity token file is too large")
        stored = json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError, UnicodeError):
        return None
    if not isinstance(stored, dict) or stored.get("auth_method") != "consumer":
        return None
    token = stored.get("token")
    email = stored.get("id_token_email")
    if not isinstance(token, dict) or not isinstance(email, str) or not email.strip():
        return None
    if not all(isinstance(token.get(key), str) and token[key].strip()
               for key in ("access_token", "refresh_token", "expiry")):
        return None
    return hashlib.sha256(f"email:{email.strip().lower()}".encode()).hexdigest()


def launch_arguments(home: Path, arguments: list[str]) -> list[str]:
    check_paths(home)
    require_cli()
    for argument in arguments:
        option = argument.split("=", 1)[0]
        if option.startswith("-"):
            option = "--" + option.lstrip("-")
        if option in {
            "--settings", "--gemini-dir", "--gemini_dir", "--app-data-dir", "--app_data_dir",
            "--remote-agent", "--remote-control", "remote-control", "--login",
        }:
            raise ValueError(f"{option} is not supported by the isolated Antigravity profile runner")
    return arguments


def t3_instance(name: str, home: Path, directory: Path) -> dict:
    return local_acp_instance("Antigravity", "agy", name, directory, "acp", "--stdio")
