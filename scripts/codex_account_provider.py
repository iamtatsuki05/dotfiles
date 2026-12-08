"""Codex account isolation through CODEX_HOME and the app-server account API."""

import hashlib
import json
import os
import selectors
import subprocess
import time
import tomllib
from pathlib import Path

ACCOUNT_STATUS_TIMEOUT = 15

CONFIG = {
    "cli_auth_credentials_store": "file",
    "forced_login_method": "chatgpt",
    "model_provider": "openai",
}
AUTH_ENVIRONMENT = {
    "OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN",
    "OPENAI_BASE_URL", "OPENAI_FEDERATION_RULE_ID", "OPENAI_IDENTITY_TOKEN_FILE",
    "OPENAI_WORKLOAD_IDENTITY_CONTEXT", "CODEX_SQLITE_HOME",
    "CODEX_REFRESH_TOKEN_URL_OVERRIDE", "CODEX_REVOKE_TOKEN_URL_OVERRIDE",
    "CODEX_APP_SERVER_LOGIN_CLIENT_ID", "CODEX_AUTHAPI_BASE_URL",
    "CODEX_AGENT_IDENTITY_AUTHAPI_BASE_URL", "CODEX_AGENT_IDENTITY_JWKS_BASE_URL",
}
ACCOUNT_CONFIG_KEYS = {
    *CONFIG, "forced_chatgpt_workspace_id", "chatgpt_base_url", "model_providers",
    "profile", "profiles", "sqlite_home",
}
VALUE_OPTIONS = {"-m", "--model", "-C", "--cd", "-a", "--ask-for-approval", "-s", "--sandbox",
                 "--add-dir", "--image", "-i", "--enable", "--disable"}
BLOCKED_COMMANDS = {"login", "logout", "app", "remote-control", "cloud"}
BLOCKED_OPTIONS = {"-p", "--profile", "--oss", "--local-provider", "--remote", "--remote-auth-token-env"}


def environment(home: Path) -> dict[str, str]:
    result = {key: value for key, value in os.environ.items() if key not in AUTH_ENVIRONMENT}
    result["CODEX_HOME"] = str(home)
    return result


def prepare(home: Path) -> None:
    path = home / "config.toml"
    if path.is_symlink() or (home / "auth.json").is_symlink():
        raise ValueError("Codex profile config.toml and auth.json must not be symlinks")
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        with path.open("rb") as stream:
            settings = tomllib.load(stream)
        if any(settings.get(key) != value for key, value in CONFIG.items()):
            raise ValueError("Codex profile config must use file credentials, ChatGPT login and the OpenAI provider")
    else:
        with os.fdopen(descriptor, "w") as stream:
            stream.write("".join(f"{key} = {json.dumps(value)}\n" for key, value in CONFIG.items()))


def launch_arguments(home: Path, arguments: list[str]) -> list[str]:
    prepare(home)
    command_seen = False
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--":
            break
        option = argument.split("=", 1)[0]
        if option in BLOCKED_OPTIONS or (argument.startswith("-p") and not argument.startswith("--")):
            raise ValueError(f"Codex account profiles do not support {option}")
        config = None
        if argument in ("-c", "--config"):
            index += 1
            if index >= len(arguments):
                raise ValueError("Codex configuration override requires a value")
            config = arguments[index]
        elif argument.startswith("--config="):
            config = argument[len("--config="):]
        elif argument.startswith("-c") and not argument.startswith("--"):
            config = argument[2:]
        if config is not None and config.split("=", 1)[0].strip().split(".", 1)[0] in ACCOUNT_CONFIG_KEYS:
            raise ValueError("Codex account configuration cannot be overridden")
        if not command_seen and not argument.startswith("-"):
            if argument in BLOCKED_COMMANDS:
                raise ValueError(f"Use codex-account auth-login for authentication; {argument} is unsupported")
            command_seen = True
        if option in VALUE_OPTIONS and "=" not in argument:
            index += 1
        index += 1
    fixed = []
    for key, value in CONFIG.items():
        fixed.extend(["-c", f"{key}={json.dumps(value)}"])
    return fixed + arguments


def login(home: Path) -> None:
    prepare(home)
    arguments = launch_arguments(home, [])
    result = subprocess.run(["codex", *arguments, "login"], env=environment(home), cwd=home, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"Codex login failed with exit status {result.returncode}")


def app_server_request(home: Path, method: str, params: dict | None = None) -> dict:
    process = subprocess.Popen(
        ["codex", *launch_arguments(home, []), "app-server"],
        env=environment(home), cwd=home, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    messages = [
        {"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "codex-account", "version": "1.0"},
            "capabilities": {"experimentalApi": True},
        }},
        {"method": "initialized"},
        {"id": 2, "method": method, **({} if params is None else {"params": params})},
    ]
    try:
        process.stdin.write(b"".join((json.dumps(message) + "\n").encode() for message in messages))
        process.stdin.flush()
        deadline = time.monotonic() + ACCOUNT_STATUS_TIMEOUT
        buffer = b""
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline:
                if not selector.select(max(0, deadline - time.monotonic())):
                    break
                chunk = os.read(process.stdout.fileno(), 65536)
                if not chunk:
                    raise RuntimeError(f"Codex app-server exited before answering {method}")
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    response = json.loads(line)
                    if response.get("id") not in (1, 2):
                        continue
                    if "error" in response:
                        raise RuntimeError(f"Codex app-server could not answer {method}")
                    if response["id"] == 2:
                        result = response.get("result")
                        if not isinstance(result, dict):
                            raise RuntimeError(f"Codex app-server returned an invalid {method} result")
                        return result
        raise RuntimeError(f"Codex app-server {method} timed out")
    finally:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stdin.close()
        process.stdout.close()


def read_account(home: Path) -> dict:
    return app_server_request(home, "account/read", {"refreshToken": False})


def rate_limits(home: Path) -> dict:
    return app_server_request(home, "account/rateLimits/read")


def identity(home: Path) -> str | None:
    prepare(home)
    result = read_account(home)
    account = result.get("account")
    if account is None or (isinstance(account, dict) and account.get("type") != "chatgpt"):
        return None
    routing = result.get("workspaceRouting")
    user = result.get("userId")
    workspace = routing.get("chatgptAccountId") if isinstance(routing, dict) else None
    if not isinstance(user, str) or not user or not isinstance(workspace, str) or not workspace:
        raise RuntimeError("Codex account/read must return userId and workspaceRouting.chatgptAccountId; update Codex")
    return hashlib.sha256(f"{user}\0{workspace}".encode()).hexdigest()


def t3_config(home: Path) -> dict:
    return {"homePath": str(home), "setupMode": "existing"}
