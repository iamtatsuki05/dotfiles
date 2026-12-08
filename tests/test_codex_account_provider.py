"""Verify isolated Codex provider behavior without real credentials."""

import hashlib
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import codex_account_provider as provider


class CodexAccountProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="codex-account-provider-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        executable = self.bin / "codex"
        executable.write_text(
            """#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
Path(os.environ["TEST_CALL"]).write_text(json.dumps({"args":sys.argv[1:], "home":os.environ["CODEX_HOME"], "pid":os.getpid()}))
if "login" in sys.argv:
    raise SystemExit(int(os.environ.get("TEST_LOGIN_EXIT", "0")))
if os.environ.get("TEST_HANG"):
    time.sleep(30)
for line in sys.stdin:
    request=json.loads(line)
    if request.get("method")=="initialize":
        assert request["params"]["capabilities"]["experimentalApi"]
        print(json.dumps({"id":request["id"],"result":{}}),flush=True)
    elif request.get("method")=="account/read":
        assert request["params"]=={"refreshToken":False}
        print(json.dumps({"method":"notice","params":{}}),flush=True)
        print(json.dumps({"id":request["id"],"result":json.loads(os.environ["TEST_ACCOUNT"])}),flush=True)
    elif request.get("method")=="account/rateLimits/read":
        assert "params" not in request
        print(json.dumps({"id":request["id"],"result":{"rateLimits":{"primary":{"usedPercent":5}}}}),flush=True)
"""
        )
        executable.chmod(0o755)
        self.account = {
            "account": {"type": "chatgpt", "email": "person@example.test", "planType": "pro"},
            "userId": "user-fixture",
            "workspaceRouting": {"chatgptAccountId": "workspace-fixture"},
            "requiresOpenaiAuth": True,
        }
        self.env = patch.dict(os.environ, {
            "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
            "TEST_CALL": str(self.home / "call.json"),
            "TEST_ACCOUNT": json.dumps(self.account),
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_environment_removes_external_auth_and_shared_state(self):
        with patch.dict(os.environ, {
            "OPENAI_API_KEY": "fixture", "CODEX_ACCESS_TOKEN": "fixture",
            "CODEX_HOME": "/wrong", "CODEX_SQLITE_HOME": "/shared",
            "CODEX_REFRESH_TOKEN_URL_OVERRIDE": "https://invalid.test",
            "EDITOR": "vim",
        }):
            environment = provider.environment(self.home)
        self.assertEqual(environment["CODEX_HOME"], str(self.home))
        self.assertEqual(environment["EDITOR"], "vim")
        for key in ("OPENAI_API_KEY", "CODEX_ACCESS_TOKEN", "CODEX_SQLITE_HOME", "CODEX_REFRESH_TOKEN_URL_OVERRIDE"):
            self.assertNotIn(key, environment)

    def test_prepare_creates_private_config_and_rejects_conflicts(self):
        provider.prepare(self.home)
        path = self.home / "config.toml"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        original = path.read_text()
        path.write_text(original + '\nmodel = "fixture-model"\n')
        provider.prepare(self.home)
        self.assertIn('model = "fixture-model"', path.read_text())
        path.write_text('cli_auth_credentials_store = "keyring"\n')
        with self.assertRaises(ValueError):
            provider.prepare(self.home)
        self.assertEqual(path.read_text(), 'cli_auth_credentials_store = "keyring"\n')

    def test_identity_uses_user_and_workspace_without_storing_account_data(self):
        provider.prepare(self.home)
        expected = hashlib.sha256(b"user-fixture\0workspace-fixture").hexdigest()
        self.assertEqual(provider.identity(self.home), expected)
        self.account["workspaceRouting"]["chatgptAccountId"] = "other-workspace"
        with patch.dict(os.environ, {"TEST_ACCOUNT": json.dumps(self.account)}):
            self.assertNotEqual(provider.identity(self.home), expected)
        call = json.loads((self.home / "call.json").read_text())
        self.assertEqual(call["home"], str(self.home))
        self.assertIn("app-server", call["args"])

    def test_identity_handles_missing_login_and_rejects_ambiguous_identity(self):
        provider.prepare(self.home)
        for account in (None, {"type": "apiKey"}):
            with patch.dict(os.environ, {"TEST_ACCOUNT": json.dumps({"account": account})}):
                self.assertIsNone(provider.identity(self.home))
        self.account["workspaceRouting"] = None
        with patch.dict(os.environ, {"TEST_ACCOUNT": json.dumps(self.account)}):
            with self.assertRaises(RuntimeError):
                provider.identity(self.home)

    def test_status_timeout_terminates_the_owned_server(self):
        provider.prepare(self.home)
        with patch.dict(os.environ, {"TEST_HANG": "1"}), patch.object(provider, "ACCOUNT_STATUS_TIMEOUT", 0.2):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                provider.identity(self.home)
        call = json.loads((self.home / "call.json").read_text())
        with self.assertRaises(ProcessLookupError):
            os.kill(call["pid"], 0)

    def test_rate_limits_use_the_isolated_home(self):
        self.assertEqual(provider.rate_limits(self.home), {"rateLimits": {"primary": {"usedPercent": 5}}})
        self.assertEqual(json.loads((self.home / "call.json").read_text())["home"], str(self.home))

    def test_symlinked_config_is_rejected_without_changing_its_target(self):
        source = self.home / "shared-config"
        source.write_text("shared")
        (self.home / "config.toml").symlink_to(source)
        with self.assertRaises(ValueError):
            provider.prepare(self.home)
        self.assertEqual(source.read_text(), "shared")

    def test_login_and_t3_use_the_same_isolated_home(self):
        provider.prepare(self.home)
        provider.login(self.home)
        call = json.loads((self.home / "call.json").read_text())
        self.assertIn("login", call["args"])
        self.assertEqual(call["home"], str(self.home))
        self.assertEqual(provider.t3_config(self.home), {"homePath": str(self.home), "setupMode": "existing"})
        with patch.dict(os.environ, {"TEST_LOGIN_EXIT": "4"}):
            with self.assertRaises(RuntimeError):
                provider.login(self.home)

    def test_launch_preserves_prompt_and_model_but_blocks_account_redirection(self):
        arguments = ["exec", "-m", "fixture-model", "explain login and logout"]
        result = provider.launch_arguments(self.home, arguments)
        self.assertEqual(result[-len(arguments):], arguments)
        self.assertEqual(provider.launch_arguments(self.home, ["-c", 'model="fixture"'])[-2:], ["-c", 'model="fixture"'])
        for arguments in (
            ["login"], ["logout"], ["app"], ["remote-control"], ["--remote", "ws://localhost"],
            ["--config", 'model_provider="other"'], ["-ccli_auth_credentials_store=\"keyring\""],
            ["--config=chatgpt_base_url=\"https://invalid.test\""], ["--profile", "other"], ["--oss"],
        ):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                provider.launch_arguments(self.home, arguments)


if __name__ == "__main__":
    unittest.main()
