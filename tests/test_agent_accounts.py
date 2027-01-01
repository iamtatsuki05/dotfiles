import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import agy_account_provider
import dsh_account_provider
import hermes_account
import pi_account_provider
import pi_ai_credentials
from agent_accounts import Accounts, validate_name


class AccountTest(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.directory = self.root / "codex-account"
        self.directory.mkdir()
        self.settings = self.root / "settings.json"
        self.original = {"providerInstances": {"codex": {
            "driver": "codex", "displayName": "Original", "config": {
                "setupMode": "managed", "shadowHomePath": "original", "customModels": ["example"]
            }}}, "other": 12}
        self.settings.write_text(json.dumps(self.original))
        (self.directory / "t3-settings.json").symlink_to(self.settings)
        self.adapter = Mock()
        self.adapter.identity.return_value = "account-1"
        self.adapter.t3_config.side_effect = lambda home: {
            "setupMode": "existing", "homePath": str(home), "shadowHomePath": ""
        }
        self.accounts = Accounts("codex", self.adapter, self.directory)

    def test_register_switch_clear_and_preserve_provider_settings(self):
        for name in ("work", "personal"):
            self.accounts.login(name)
            self.accounts.select(name)
            self.assertEqual(self.accounts.selected(), name)
            current = json.loads(self.settings.read_text())
            config = current["providerInstances"]["codex"]["config"]
            self.assertEqual(config["homePath"], str(self.directory / "accounts" / name / "home"))
            self.assertEqual(config["shadowHomePath"], "")
            self.assertEqual(config["customModels"], ["example"])
        self.accounts.select(None)
        self.assertIsNone(self.accounts.selected())
        current = json.loads(self.settings.read_text())
        self.assertEqual(current["providerInstances"]["codex"], self.original["providerInstances"]["codex"])
        self.assertEqual(len(current["providerInstances"]), 3)
        self.assertEqual(current["other"], 12)

    def test_clear_restores_implicit_provider(self):
        self.settings.write_text('{"providerInstances":{}}')
        self.accounts.login("work")
        self.accounts.select("work")
        self.accounts.select(None)
        self.assertNotIn("codex", json.loads(self.settings.read_text())["providerInstances"])

    def test_agy_uses_registered_profiles_as_local_acp_commands(self):
        directory = self.root / "custom config" / "agy-account"
        directory.mkdir(parents=True)
        (directory / "t3-settings.json").symlink_to(self.settings)
        self.adapter.t3_instance = agy_account_provider.t3_instance
        accounts = Accounts("agy", self.adapter, directory)
        original = {"antigravity": {"driver": "antigravity", "enabled": True}}
        self.settings.write_text(json.dumps({"providerInstances": original}))
        for name in ("personal", "work"):
            accounts.login(name)
        providers = json.loads(self.settings.read_text())["providerInstances"]
        self.assertEqual(providers.pop("antigravity"), original["antigravity"])
        self.assertEqual(len(providers), 2)
        for entry in providers.values():
            self.assertTrue(entry["enabled"])
            self.assertEqual(entry["driver"], "acpRegistry")
            config = entry["config"]
            self.assertEqual(config["source"], "local")
            self.assertEqual(config["commandPath"], "python3")
            name = config["commandArgs"][2]
            self.assertEqual(config["commandArgs"], [
                str(Path(__file__).resolve().parents[1] / "scripts/agent_accounts.py"),
                "agy", name, "acp", "--stdio",
            ])
            self.assertIn(name, ("work", "personal"))
            self.assertEqual(entry["displayName"], f"Antigravity ({name})")
            self.assertEqual(entry["environment"], [
                {"name": "XDG_CONFIG_HOME", "value": str(directory.parent), "sensitive": False}
            ])
        before = self.settings.read_bytes()
        accounts.list_profiles()
        self.assertEqual(self.settings.read_bytes(), before)
        self.adapter.identity.return_value = None
        accounts.list_profiles()
        providers = json.loads(self.settings.read_text())["providerInstances"]
        self.assertTrue(providers.pop("antigravity")["enabled"])
        self.assertTrue(all(not p["enabled"] for p in providers.values()))

    def test_list_reports_a_failing_profile_and_still_syncs_the_rest(self):
        for name in ("broken", "work"):
            self.accounts.login(name)
        self.adapter.identity.side_effect = lambda home: (_ for _ in ()).throw(ValueError("lookup failed")) \
            if home.parent.name == "broken" else "account-1"
        with patch("builtins.print") as output:
            self.accounts.list_profiles()
        lines = [call.args[0] for call in output.call_args_list]
        self.assertEqual(lines, ["broken\terror: lookup failed", "work\tlogged in"])
        named = {v["displayName"]: v["enabled"] for k, v in self.providers_of(self.settings).items() if k != "codex"}
        self.assertEqual(named, {"Codex (broken)": False, "Codex (work)": True})

    def providers_of(self, path):
        return json.loads(path.read_text())["providerInstances"]

    def test_wrong_account_is_disabled_and_cannot_launch(self):
        self.accounts.login("work")
        self.adapter.identity.return_value = "other"
        with self.assertRaises(ValueError):
            self.accounts.login("work")
        with self.assertRaises(ValueError):
            self.accounts.run("work", ["--version"])
        self.accounts.list_profiles()
        named = [v for k, v in json.loads(self.settings.read_text())["providerInstances"].items() if k != "codex"]
        self.assertEqual([item["enabled"] for item in named], [False])
        with self.assertRaises(ValueError):
            self.accounts.select("work")

    def test_native_and_managed_arguments(self):
        with patch("os.execvp") as native:
            self.accounts.run(None, ["--version"])
            native.assert_called_once_with("codex", ["codex", "--version"])
        self.accounts.login("work")
        self.adapter.launch_arguments.side_effect = lambda home, arguments: arguments
        self.adapter.environment.return_value = {"PROFILE": "work"}
        with patch("subprocess.Popen") as launch:
            launch.return_value.__enter__.return_value.wait.return_value = 8
            self.assertEqual(self.accounts.run("work", ["exec", "two words"]), 8)
            launch.assert_called_once_with(["codex", "exec", "two words"], env={"PROFILE": "work"})

    def test_bad_profiles_never_launch_login(self):
        for name in ("../escape", "default", "-bad", ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.accounts.login(name)
        (self.directory / "accounts").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.accounts.login("work")
        self.adapter.login.assert_not_called()


def jwt(claims):
    encode = lambda value: base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()
    return f"{encode({'alg': 'none'})}.{encode(claims)}.signature"


def chatgpt(account="acct-1", user="user-1", **extra):
    claims = {pi_ai_credentials.OPENAI_CLAIM: {"chatgpt_account_id": account, "chatgpt_user_id": user}}
    return {"type": "oauth", "access": jwt(claims), "refresh": "refresh-" + account, "expires": 1, **extra}


def chatgpt_api(subject="user-1"):
    return {"type": "oauth", "access": jwt({"sub": subject}), "refresh": "refresh-" + subject, "expires": 1}


def claude(refresh="refresh-1", expires=1):
    return {"type": "oauth", "access": "claude-access", "refresh": refresh, "expires": expires}


def google_plan(**extra):
    return {"type": "oauth", "access": "google-access", "refresh": "google-refresh", "expires": LIVE,
            "dpopKey": {"kty": "EC", "crv": "P-256", "x": "x", "y": "y", "d": "private"}, **extra}


LIVE = 2 ** 53


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


class HarnessCredentialTest(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.home = self.root / "home"
        self.home.mkdir()

    def write_pi(self, value):
        (self.home / "auth.json").write_text(json.dumps(value))

    def write_dsh(self, models, other=None):
        records = {f"llm-pi-ai/{k}": {"kind": "llm", "payload": v} for k, v in models.items()}
        records.update(other or {})
        (self.home / ".credentials.yaml").write_text(json.dumps({"records": records}))

    def test_pi_chatgpt_identity_survives_token_rotation(self):
        self.assertIsNone(pi_account_provider.identity(self.home))
        self.write_pi({"openai-codex": chatgpt()})
        self.assertEqual(pi_account_provider.identity(self.home), digest("chatgpt:acct-1:user-1"))
        self.write_pi({"openai-codex": chatgpt(account="acct-2")})
        self.assertEqual(pi_account_provider.identity(self.home), digest("chatgpt:acct-2:user-1"))
        self.write_pi({"openai": chatgpt_api()})
        self.assertEqual(pi_account_provider.identity(self.home), digest("chatgpt-user:user-1"))
        self.write_pi({"openai": chatgpt_api("user-2")})
        self.assertEqual(pi_account_provider.identity(self.home), digest("chatgpt-user:user-2"))

    def test_chatgpt_token_without_account_is_not_identified(self):
        self.write_pi({"openai": {"type": "oauth", "access": "not-a-jwt", "refresh": "r", "expires": 1}})
        self.assertIsNone(pi_account_provider.identity(self.home))

    def test_pi_ultra_pins_the_grant_and_excludes_api_keys_and_proxy(self):
        self.write_pi({"google-ai-ultra": google_plan()})
        initial = pi_account_provider.identity(self.home)
        self.assertRegex(initial, r"^[0-9a-f]{64}$")
        self.write_pi({"google-ai-ultra": google_plan(access="renewed", dpopNonce="new")})
        self.assertEqual(pi_account_provider.identity(self.home), initial)
        self.write_pi({"google-ai-ultra": google_plan(refresh="other")})
        self.assertNotEqual(pi_account_provider.identity(self.home), initial)
        with patch.dict("os.environ", {"GOOGLE_API_KEY": "x", "GEMINI_API_KEY": "x",
                                       "BILI_NATIVE_PI": "1", "BILI_PROVIDER_REWRITES": "{}"}, clear=True):
            self.assertEqual(pi_account_provider.environment(self.home), {
                "PI_CODING_AGENT_DIR": str(self.home), "BILI_NATIVE_PI": "0"})

    def test_pi_ultra_rejects_incomplete_or_mixed_logins_and_is_not_available_in_dsh(self):
        for login in (google_plan(dpopKey={}), google_plan(refresh=""), google_plan(expires=None)):
            self.write_pi({"google-ai-ultra": login})
            self.assertIsNone(pi_account_provider.identity(self.home))
        for stored in ({"google-ai-ultra": {"type": "api_key", "key": "x"}},
                       {"google-ai-ultra": google_plan(), "openai": chatgpt_api()}):
            self.write_pi(stored)
            with self.assertRaises(ValueError):
                pi_account_provider.identity(self.home)
        self.write_dsh({"google-ai-ultra": google_plan()})
        with self.assertRaises(ValueError):
            dsh_account_provider.identity(self.home)

    def test_profile_must_hold_exactly_one_supported_subscription(self):
        for stored in (
            {"openai": chatgpt(), "anthropic": claude()},
            {"openai": {"type": "api_key", "key": "fixture"}},
            {"github-copilot": claude()},
            {"anthropic": {"type": "oauth", "access": "x"}},
        ):
            self.write_pi(stored)
            with self.subTest(stored=list(stored)), self.assertRaisesRegex(ValueError, "exactly one"):
                pi_account_provider.identity(self.home)
        self.write_pi({})
        self.assertIsNone(pi_account_provider.identity(self.home))
        (self.home / "auth.json").write_text("garbage")
        self.assertIsNone(pi_account_provider.identity(self.home))

    def test_claude_identity_is_looked_up_with_a_live_token_and_kept_while_the_token_is_expired(self):
        profile = {"account": {"uuid": "a-1"}, "organization": {"uuid": "o-1"}}
        self.write_pi({"anthropic": claude(expires=LIVE)})
        with patch.object(pi_ai_credentials, "claude_profile", return_value=profile) as lookup:
            first = pi_account_provider.identity(self.home)
            self.assertEqual(first, digest("claude:a-1:o-1"))
            lookup.side_effect = ValueError("offline")
            self.assertEqual(pi_account_provider.identity(self.home), first)
            self.write_pi({"anthropic": claude(refresh="rotated")})
            self.assertEqual(pi_account_provider.identity(self.home), first)
            self.write_pi({"anthropic": claude(refresh="rotated", expires=LIVE)})
            with self.assertRaises(ValueError):
                pi_account_provider.identity(self.home)
            lookup.side_effect = None
            lookup.return_value = {"account": {"uuid": "a-2"}, "organization": {"uuid": "o-1"}}
            self.assertEqual(pi_account_provider.identity(self.home), digest("claude:a-2:o-1"))
            lookup.return_value = {"account": {"uuid": "a-1"}, "organization": {}}
            self.write_pi({"anthropic": claude(refresh="third", expires=LIVE)})
            self.assertIsNone(pi_account_provider.identity(self.home))

    def test_dsh_identity_reads_only_llm_subscription_records(self):
        other = {"client-connection/browser-session": {"kind": "session", "payload": {"type": "cookie"}}}
        self.write_dsh({"openai-codex": chatgpt(accountId="acct-9")}, other)
        self.assertEqual(dsh_account_provider.identity(self.home), digest("chatgpt:acct-9:user-1"))
        self.write_dsh({"openai-codex": chatgpt(), "anthropic": claude()}, other)
        with self.assertRaisesRegex(ValueError, "exactly one"):
            dsh_account_provider.identity(self.home)
        self.write_dsh({}, other)
        self.assertIsNone(dsh_account_provider.identity(self.home))

    def test_dsh_reports_missing_pyyaml(self):
        self.write_dsh({"openai-codex": chatgpt()})
        with patch.dict(sys.modules, {"yaml": None}), self.assertRaisesRegex(ValueError, "PyYAML"):
            dsh_account_provider.identity(self.home)

    def test_symlinked_credential_files_are_rejected(self):
        target = self.root / "shared.json"
        target.write_text("{}")
        (self.home / "auth.json").symlink_to(target)
        with self.assertRaises(ValueError):
            pi_account_provider.identity(self.home)
        with patch.object(pi_account_provider, "BASE", self.root / "base"), self.assertRaises(ValueError):
            pi_account_provider.prepare(self.home)

    def test_sharing_links_user_config_without_credentials_and_is_idempotent(self):
        base = self.root / "base"
        (base / "extensions").mkdir(parents=True)
        for name in ("settings.json", "auth.json", "run.lock", "scratch.tmp"):
            (base / name).write_text("{}")
        (base / "settings.json").write_text('{"defaultProvider": "base"}')
        with patch.object(pi_account_provider, "BASE", base):
            pi_account_provider.prepare(self.home)
            (self.home / "settings.json").write_text('{"defaultProvider": "anthropic"}')
            pi_account_provider.prepare(self.home)
            self.assertEqual((self.home / "extensions").readlink(), base / "extensions")
            self.assertFalse((self.home / "settings.json").is_symlink())
            self.assertEqual((base / "settings.json").read_text(), '{"defaultProvider": "base"}')
            for name in ("auth.json", "run.lock", "scratch.tmp"):
                self.assertFalse((self.home / name).exists())
            (self.home / "extensions").unlink()
            (self.home / "extensions").symlink_to(self.root)
            with self.assertRaises(ValueError):
                pi_account_provider.prepare(self.home)

    def test_dsh_sharing_excludes_its_credential_file(self):
        base = self.root / "base"
        base.mkdir()
        for name in (".credentials.yaml", "AGENTS.md"):
            (base / name).write_text("")
        with patch.object(dsh_account_provider, "BASE", base):
            dsh_account_provider.prepare(self.home)
        self.assertTrue((self.home / "AGENTS.md").is_symlink())
        self.assertFalse((self.home / ".credentials.yaml").exists())

    def test_environment_drops_api_keys_and_points_at_the_profile(self):
        keys = {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_OAUTH_TOKEN": "x", "OPENAI_API_KEY": "x",
                "DEEPSEEK_API_KEY": "x", "PATH": "/bin"}
        with patch.dict("os.environ", keys, clear=True):
            pi = pi_account_provider.environment(self.home)
            dsh = dsh_account_provider.environment(self.home)
        self.assertEqual(pi, {"PATH": "/bin", "DEEPSEEK_API_KEY": "x", "PI_CODING_AGENT_DIR": str(self.home)})
        self.assertEqual(dsh, {"PATH": "/bin", "DSH_HOME": str(self.home)})

    def test_pi_arguments_cannot_supply_credentials(self):
        with patch.object(pi_account_provider, "BASE", self.root / "base"):
            self.assertEqual(pi_account_provider.launch_arguments(self.home, ["-p", "hi"]), ["-p", "hi"])
            for argument in ("--api-key", "--api-key=secret"):
                with self.assertRaises(ValueError):
                    pi_account_provider.launch_arguments(self.home, [argument])

    def test_login_runs_the_harness_in_the_profile_environment(self):
        with patch.object(pi_account_provider, "BASE", self.root / "base"), \
                patch.object(pi_account_provider.subprocess, "run") as run:
            pi_account_provider.login(self.home)
        self.assertEqual(run.call_args.args[0], ["pi"])
        self.assertEqual(run.call_args.kwargs["env"]["PI_CODING_AGENT_DIR"], str(self.home))
        self.assertEqual(run.call_args.kwargs["env"]["BILI_NATIVE_PI"], "0")
        with patch.object(dsh_account_provider, "BASE", self.root / "base"), \
                patch.object(dsh_account_provider.subprocess, "Popen") as popen:
            dsh_account_provider.login(self.home)
        self.assertEqual(popen.call_args.args[0], ["dsh", "web"])
        self.assertEqual(popen.call_args.kwargs["env"]["DSH_HOME"], str(self.home))


class HarnessAccountTest(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.settings = self.root / "settings.json"
        self.settings.write_text(json.dumps({"providerInstances": {"pi": {"driver": "pi"}}}))
        for provider in (pi_account_provider, dsh_account_provider):
            patcher = patch.object(provider, "BASE", self.root / "no-base")
            patcher.start()
            self.addCleanup(patcher.stop)

    def link(self, tool):
        directory = self.root / "config" / f"{tool}-account"
        directory.mkdir(parents=True)
        (directory / "t3-settings.json").symlink_to(self.settings)
        return directory

    def providers(self):
        return json.loads(self.settings.read_text())["providerInstances"]

    def test_pi_profile_registers_a_native_t3_pi_instance_and_tracks_the_login(self):
        directory = self.link("pi")
        accounts = Accounts("pi", pi_account_provider, directory)

        def sign_in(account):
            return lambda *args, **kwargs: (accounts.store / "work/home/auth.json").write_text(
                json.dumps({"openai-codex": chatgpt(account=account)}))

        with patch.object(pi_account_provider.subprocess, "run", side_effect=sign_in("acct-1")):
            accounts.login("work")
        home = directory / "accounts/work/home"
        providers = self.providers()
        self.assertEqual(providers.pop("pi"), {"driver": "pi"})
        [(key, entry)] = providers.items()
        self.assertEqual(key, "pi-account-" + hashlib.sha256(str(home).encode()).hexdigest()[:32])
        self.assertEqual(entry, {
            "driver": "pi", "displayName": "Pi (work)", "config": {}, "enabled": True,
            "environment": [{"name": "PI_CODING_AGENT_DIR", "value": str(home), "sensitive": False}],
        })
        with patch.object(pi_account_provider.subprocess, "run", side_effect=sign_in("acct-2")), \
                self.assertRaisesRegex(ValueError, "identity changed"):
            accounts.login("work")
        accounts.list_profiles()
        self.assertFalse(self.providers()[key]["enabled"])
        with self.assertRaises(ValueError):
            accounts.run("work", [])

    def test_dsh_profile_registers_a_local_acp_instance_for_its_profile(self):
        directory = self.link("dsh")
        accounts = Accounts("dsh", dsh_account_provider, directory)

        def sign_in(*args, **kwargs):
            (accounts.store / "work/home/.credentials.yaml").write_text(json.dumps({"records": {
                "llm-pi-ai/openai-codex": {"kind": "llm", "payload": chatgpt(accountId="acct-1")}}}))
            return MagicMock()

        with patch.object(dsh_account_provider.subprocess, "Popen", side_effect=sign_in):
            accounts.login("work")
        [(key, entry)] = [(k, v) for k, v in self.providers().items() if k != "pi"]
        script = Path(__file__).resolve().parents[1] / "scripts/agent_accounts.py"
        self.assertEqual(entry, {
            "driver": "acpRegistry", "displayName": "DeepSeek Harness (work)", "enabled": True,
            "config": {"source": "local", "commandPath": "python3",
                       "commandArgs": [str(script), "dsh", "work", "--profile", "acp"]},
            "environment": [{"name": "XDG_CONFIG_HOME", "value": str(directory.parent), "sensitive": False}],
        })

    def test_pi_ultra_syncs_a_direct_pi_instance_and_handles_profile_replacement(self):
        directory = self.link("pi")
        accounts = Accounts("pi", pi_account_provider, directory)

        def login(home):
            (home / "auth.json").write_text(json.dumps({"google-ai-ultra": google_plan()}))

        with patch.object(pi_account_provider, "login", side_effect=login):
            accounts.login("ultra")
            accounts.list_profiles()
        home = directory / "accounts/ultra/home"
        key, = self.providers().keys() - {"pi"}
        base = [{"name": "PI_CODING_AGENT_DIR", "value": str(home), "sensitive": False}]
        direct = [
            *base,
            {"name": "BILI_NATIVE_PI", "value": "0", "sensitive": False},
            {"name": "BILI_PROVIDER_REWRITES", "value": "{}", "sensitive": False},
        ]
        self.assertEqual(self.providers()[key], {
            "driver": "pi", "displayName": "Pi (ultra)", "config": {}, "enabled": True, "environment": direct,
        })
        self.assertEqual(self.providers()["pi"], {"driver": "pi"})
        (home / "auth.json").write_text(json.dumps({"openai": chatgpt_api()}))
        accounts.list_profiles()
        self.assertFalse(self.providers()[key]["enabled"])
        with patch.object(pi_account_provider, "login"), patch("builtins.input", return_value="ultra"):
            accounts.login("ultra", replace=True)
        self.assertEqual(self.providers()[key]["environment"], base)
        with patch.object(pi_account_provider, "login", side_effect=login), patch("builtins.input", return_value="ultra"):
            accounts.login("ultra", replace=True)
        self.assertTrue(self.providers()[key]["enabled"])
        self.assertEqual(self.providers()[key]["environment"], direct)
        data = json.loads(self.settings.read_text())
        data["providerInstances"][key]["environment"][0]["value"] = "/other"
        self.settings.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "conflicting T3 environment"):
            accounts.list_profiles()

    def test_hermes_ultra_uses_the_google_plugins_own_account_label(self):
        directory = self.link("hermes")
        with patch.object(hermes_account.subprocess, "run") as run:
            hermes_account.main(["auth-login", "google-ai-ultra"], directory, validate_name)
            run.assert_called_once_with(["hermes", "auth", "add", "google-ai-ultra"], check=True)
        self.assertEqual(self.providers(), {"pi": {"driver": "pi"}})

    def test_hermes_registers_one_t3_instance_after_native_pool_commands(self):
        directory = self.root / "config" / "hermes-account"
        with patch.object(hermes_account.subprocess, "run") as run:
            hermes_account.main(["auth-login", "work", "anthropic"], directory, validate_name)
            run.assert_called_once_with(
                ["hermes", "auth", "add", "anthropic", "--type", "oauth", "--label=work"], check=True)
        self.assertEqual(self.providers(), {"pi": {"driver": "pi"}})
        directory.mkdir(parents=True)
        (directory / "t3-settings.json").symlink_to(self.settings)
        with patch.object(hermes_account.subprocess, "run") as run:
            hermes_account.main(["auth-login", "work", "openai-codex"], directory, validate_name)
            hermes_account.main(["list"], directory, validate_name)
            self.assertEqual(run.call_args.args[0], ["hermes", "auth", "list"])
        self.assertEqual(self.providers()["hermes-account"], {
            "driver": "acpRegistry", "displayName": "Hermes", "enabled": True,
            "config": {"source": "local", "commandPath": "hermes", "commandArgs": ["acp"]},
        })
        self.assertEqual(len(self.providers()), 2)
        data = json.loads(self.settings.read_text())
        data["providerInstances"]["hermes-account"]["config"]["commandArgs"] = ["other"]
        self.settings.write_text(json.dumps(data))
        with patch.object(hermes_account.subprocess, "run"), self.assertRaises(ValueError):
            hermes_account.main(["list"], directory, validate_name)
        data["providerInstances"]["hermes-account"].update(
            config={"source": "local", "commandPath": "hermes", "commandArgs": ["acp"]},
            displayName="My Hermes", enabled=False)
        self.settings.write_text(json.dumps(data))
        with patch.object(hermes_account.subprocess, "run"):
            hermes_account.main(["list"], directory, validate_name)
        kept = self.providers()["hermes-account"]
        self.assertEqual((kept["displayName"], kept["enabled"]), ("My Hermes", False))

    def test_hermes_rejects_unknown_providers_labels_and_commands(self):
        directory = self.root / "hermes-account"
        with patch.object(hermes_account.subprocess, "run") as run:
            for arguments in (["auth-login", "work", "openrouter"], ["auth-login", "-x", "anthropic"],
                              ["auth-login", "work"], ["remove"]):
                with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                    hermes_account.main(arguments, directory, validate_name)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
