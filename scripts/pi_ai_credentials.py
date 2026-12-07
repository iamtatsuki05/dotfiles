"""Subscription login handling shared by Pi and DeepSeek Harness, which both store pi-ai credentials."""

import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import urllib.error
import urllib.request

from agent_account_settings import stage_file

BYPASS_ENVIRONMENT = {
    "ANTHROPIC_API_KEY", "ANTHROPIC_OAUTH_TOKEN", "ANTHROPIC_BASE_URL",
    "OPENAI_API_KEY", "OPENAI_BASE_URL",
}
UNSHARED_SUFFIXES = (".lock", ".tmp", ".pid")
CLAUDE_PROFILE_URL = "https://api.anthropic.com/api/oauth/profile"
CLAUDE_CACHE = ".account-claude-identity.json"
OPENAI_CLAIM = "https://api.openai.com/auth"
SUBSCRIPTION_MESSAGE = "profile must hold exactly one ChatGPT or Claude subscription login"


def environment(home_variable: str, home: Path, removed: set[str]) -> dict[str, str]:
    result = {k: v for k, v in os.environ.items() if k not in BYPASS_ENVIRONMENT | removed}
    result[home_variable] = str(home)
    return result


def share_base(base: Path, home: Path, credentials: str, copied: tuple[str, ...] = ()) -> None:
    if (home / credentials).is_symlink():
        raise ValueError(f"profile {credentials} must not be a symlink")
    if not base.is_dir():
        return
    for entry in base.iterdir():
        if entry.name == credentials or entry.name.endswith(UNSHARED_SUFFIXES):
            continue
        target = home / entry.name
        if entry.name in copied:
            if target.is_symlink():
                raise ValueError(f"profile {entry.name} must not be a symlink")
            if not target.exists():
                shutil.copyfile(entry, target)
            continue
        if not (target.is_symlink() or target.exists()):
            with contextlib.suppress(FileExistsError):
                target.symlink_to(entry)
        if target.is_symlink() and target.readlink() != entry:
            raise ValueError(f"{target} is linked somewhere other than {entry}")


def jwt_claims(token: str) -> dict:
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError):
        return {}
    return claims if isinstance(claims, dict) else {}


def chatgpt_key(credential: dict) -> str | None:
    claim = jwt_claims(credential["access"]).get(OPENAI_CLAIM)
    claim = claim if isinstance(claim, dict) else {}
    account = credential.get("accountId") or claim.get("chatgpt_account_id")
    if not isinstance(account, str) or not account:
        return None
    user = claim.get("chatgpt_user_id")
    return f"chatgpt:{account}:{user if isinstance(user, str) else ''}"


def chatgpt_user_key(credential: dict) -> str | None:
    # Pi's "ChatGPT subscription" API login issues tokens without the ChatGPT account claim.
    subject = jwt_claims(credential["access"]).get("sub")
    return f"chatgpt-user:{subject}" if isinstance(subject, str) and subject else None


def claude_profile(access: str) -> dict:
    # Same lookup Claude Code uses; Pi and DeepSeek Harness store no Claude account id.
    request = urllib.request.Request(CLAUDE_PROFILE_URL, headers={
        "Authorization": f"Bearer {access}", "anthropic-beta": "oauth-2025-04-20",
    })
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
    except (urllib.error.URLError, json.JSONDecodeError) as error:
        raise ValueError(f"could not look up the Claude account ({error}); "
                         "start the harness in this profile to refresh its login and retry") from None


def uuid_in(profile: object, section: str) -> str | None:
    value = profile.get(section) if isinstance(profile, dict) else None
    value = value.get("uuid") if isinstance(value, dict) else None
    return value if isinstance(value, str) and value else None


def claude_key(credential: dict, home: Path) -> str | None:
    # An expired access token cannot be looked up, and the harness only refreshes it after launch,
    # so the last confirmed account stands in until a live token is available again.
    digest = hashlib.sha256(credential["refresh"].encode()).hexdigest()
    cache = home / CLAUDE_CACHE
    expires = credential.get("expires")
    expired = not isinstance(expires, (int, float)) or expires <= time.time() * 1000
    try:
        cached = json.loads(cache.read_text())
        if cached["refresh"] == digest or expired:
            return cached["key"]
    except (FileNotFoundError, json.JSONDecodeError, KeyError, TypeError):
        pass
    profile = claude_profile(credential["access"])
    account, organization = (uuid_in(profile, section) for section in ("account", "organization"))
    if not (account and organization):
        return None
    key = f"claude:{account}:{organization}"
    if cache.is_symlink():
        raise ValueError(f"profile {CLAUDE_CACHE} must not be a symlink")
    with contextlib.ExitStack() as stack:
        stage_file(stack, cache, json.dumps({"refresh": digest, "key": key}).encode()).replace(cache)
    return key


ACCOUNT_KEYS = {
    "openai": lambda credential, home: chatgpt_user_key(credential),
    "openai-codex": lambda credential, home: chatgpt_key(credential),
    "anthropic": claude_key,
}


def subscription_identity(credentials: dict[str, object], home: Path) -> str | None:
    for provider, credential in credentials.items():
        if (provider not in ACCOUNT_KEYS or not isinstance(credential, dict) or credential.get("type") != "oauth"
                or not all(isinstance(credential.get(k), str) for k in ("access", "refresh"))):
            raise ValueError(f"unsupported credential for {provider}; {SUBSCRIPTION_MESSAGE}")
    if len(credentials) > 1:
        raise ValueError(SUBSCRIPTION_MESSAGE)
    for provider, credential in credentials.items():
        key = ACCOUNT_KEYS[provider](credential, home)
        return hashlib.sha256(key.encode()).hexdigest() if key else None
    return None


def read_limited(path: Path) -> str | None:
    if path.is_symlink():
        raise ValueError(f"profile {path.name} must not be a symlink")
    try:
        if path.stat().st_size > 1024 * 1024:
            raise ValueError(f"{path.name} is too large")
        return path.read_text()
    except (FileNotFoundError, UnicodeError):
        return None
