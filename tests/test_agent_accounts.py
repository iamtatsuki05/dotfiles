import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from agent_accounts import Accounts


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


if __name__ == "__main__":
    unittest.main()
