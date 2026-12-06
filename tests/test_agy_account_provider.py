import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "scripts/agy_account_provider.py"
SPEC = importlib.util.spec_from_file_location("agy_account_provider", MODULE)
provider = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(provider)


class AgyAccountProviderTests(unittest.TestCase):
    def test_environment_isolates_home_and_external_credentials(self):
        with patch.dict(os.environ, {
            "HOME": "/original", "XDG_CONFIG_HOME": "/shared/config",
            "AGY_ADC_AUTH": "true", "GOOGLE_APPLICATION_CREDENTIALS": "/shared/adc",
            "JETSKI_OAUTH_TOKEN": "fixture", "GEMINI_API_KEY": "fixture",
            "AGY_LLM_GATEWAY_URL": "https://example.test", "PATH": "/bin", "AGY_CLI_THEME": "dark",
        }, clear=True):
            env = provider.environment(Path("/profiles/work"))
        self.assertEqual(env["HOME"], "/profiles/work")
        self.assertEqual(env["XDG_CONFIG_HOME"], "/profiles/work/.config")
        self.assertEqual(env["AGY_CLI_FORCE_FILE_TOKEN_STORAGE"], "1")
        self.assertEqual(env["AGY_ACP_FORCE_FILE_STORAGE"], "1")
        self.assertEqual(env["PATH"], "/bin")
        self.assertEqual(env["AGY_CLI_THEME"], "dark")
        self.assertNotIn("AGY_ADC_AUTH", env)
        self.assertNotIn("GOOGLE_APPLICATION_CREDENTIALS", env)
        self.assertNotIn("JETSKI_OAUTH_TOKEN", env)
        self.assertNotIn("GEMINI_API_KEY", env)
        self.assertNotIn("AGY_LLM_GATEWAY_URL", env)

    def test_login_uses_the_cli_token_directory(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            provider.prepare(home)
            with patch.object(provider.subprocess, "run") as run, patch.object(
                provider.subprocess, "check_output", return_value="1.5.18\n"
            ):
                provider.login(home)
            args = run.call_args.args[0]
            self.assertEqual(args, ["agy", "acp", "--gemini-dir", str(home / ".gemini"),
                                    "--app-data-dir", "antigravity-cli", "--login"])
            self.assertEqual(run.call_args.kwargs["env"]["HOME"], str(home))
            self.assertEqual(run.call_args.kwargs["env"]["AGY_ACP_FORCE_FILE_STORAGE"], "1")
            self.assertTrue(run.call_args.kwargs["check"])

    def test_native_consumer_token_identifies_account_across_rotation(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            provider.prepare(home)
            path = home / ".gemini/antigravity-cli/antigravity-oauth-token"
            self.assertIsNone(provider.identity(home))
            value = {"auth_method": "consumer", "id_token_email": " Work@Example.test ",
                     "token": {"access_token": "fixture-access", "refresh_token": "fixture-refresh",
                               "expiry": "2000-01-01T00:00:00Z"}}
            path.write_text(json.dumps(value))
            expected = hashlib.sha256(b"email:work@example.test").hexdigest()
            self.assertEqual(provider.identity(home), expected)
            value["token"]["access_token"] = "rotated"
            path.write_text(json.dumps(value))
            self.assertEqual(provider.identity(home), expected)
            value["auth_method"] = "enterprise"
            path.write_text(json.dumps(value))
            self.assertIsNone(provider.identity(home))

    def test_bad_or_unrefreshable_tokens_are_not_registered(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            provider.prepare(home)
            path = home / ".gemini/antigravity-cli/antigravity-oauth-token"
            for value in ["garbage", "null", "[]", '{"token":{}}']:
                path.write_text(value)
                self.assertIsNone(provider.identity(home))

    @patch.object(provider.subprocess, "check_output", return_value="1.5.18\n")
    def test_arguments_cannot_redirect_the_account(self, _version):
        home = Path("/profiles/work")
        self.assertEqual(provider.launch_arguments(home, ["--model", "example"]), ["--model", "example"])
        for argument in ["--settings={}", "--gemini-dir", "--app-data-dir=x", "--remote-agent", "-settings={}"]:
            with self.assertRaises(ValueError):
                provider.launch_arguments(home, [argument])

    def test_old_or_unknown_versions_cannot_start_profile_login(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            for version in ("1.5.17", "unknown", "1.5.18-dev"):
                with patch.object(provider.subprocess, "check_output", return_value=version):
                    with self.assertRaises(ValueError):
                        provider.launch_arguments(home, [])
                    with self.assertRaises(ValueError):
                        provider.login(home)

    def test_symlinked_credentials_are_rejected_for_read_and_launch(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root) / "profile"
            home.mkdir()
            target = Path(root) / "shared"
            target.mkdir()
            (home / ".gemini").symlink_to(target, target_is_directory=True)
            with self.assertRaises(ValueError):
                provider.identity(home)
            with patch.object(provider.subprocess, "check_output", return_value="1.5.18"):
                with self.assertRaises(ValueError):
                    provider.launch_arguments(home, [])


if __name__ == "__main__":
    unittest.main()
