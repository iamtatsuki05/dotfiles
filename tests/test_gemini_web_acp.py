import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import setup_gemini_web_acp as acp


class GeminiWebAcpTest(unittest.TestCase):
    def test_setup_preserves_providers_and_launches_isolated_bridge(self):
        with tempfile.TemporaryDirectory(prefix="gemini acp ") as tmp:
            home = Path(tmp)
            settings = home / ".t3/userdata/settings.json"
            settings.parent.mkdir(parents=True)
            settings.write_text('{"providerInstances":{"codex":{"enabled":true}},"custom":1}')
            root = home / ".local/share/gemini-web-acp"
            root.mkdir(parents=True)
            (root / ".dotfiles-version").write_text(f"0.5.5 {acp.CHROME}\n")
            (root / "extension").mkdir()
            (root / "extension/bridge-config.json").write_text("existing profile")
            package = home / "package"
            (package / "src").mkdir(parents=True)
            (package / "extension").mkdir()
            (package / "extension/content.js").write_bytes(b"localized")
            (package / "src/browser.mjs").write_bytes(b"headless\n")
            for name in acp.PACKAGE_FILES:
                (package / name).write_text("{}")
            browser = root / acp.BROWSER
            browser.parent.mkdir(parents=True)
            browser.touch(mode=0o700)
            (package / "src/cli.mjs").write_text("""
const e = process.env;
console.log(JSON.stringify([process.argv.slice(2), e.GEMINI_WEB_ACP_BROWSER_BIN,
  e.GEMINI_WEB_ACP_TOOL_TRANSPORT, e.GEMINI_WEB_ACP_NATIVE_MCP,
  e.GEMINI_WEB_ACP_AUTO_BOOTSTRAP, e.GEMINI_WEB_ACP_URL,
  e.GEMINI_WEB_ACP_PORT, e.GEMINI_WEB_ACP_LAUNCHD_LABEL,
  e.GEMINI_WEB_ACP_DEFAULT_MODEL, e.GEMINI_WEB_ACP_DEFAULT_EFFORT,
  e.GEMINI_WEB_ACP_DIR, e.GEMINI_WEB_ACP_BRIDGE_CONFIG, e.GEMINI_WEB_ACP_MAX_PARALLEL,
  process.argv[1]]));
""")
            profiles = home / "profiles.toml"
            profiles.write_text("[profiles]\nwork = 18771\n[parallel]\nwork = 2\n")
            work = root.with_name("gemini-web-acp-work")
            (root / "runtime-data").mkdir()
            (root / "runtime-data/session").write_text(root.name)

            upstream = home / "upstream.tar.gz"
            with tarfile.open(upstream, "w:gz") as bundle:
                bundle.add(package, arcname=f"gemini-web-acp-{acp.VERSION}")

            def download_bridge(url, archive, digest):
                self.assertEqual(digest, acp.BRIDGE_SHA256)
                self.assertIn(f"iamtatsuki05/gemini-web-acp/tar.gz/{acp.VERSION}", url)
                shutil.copyfile(upstream, archive)

            with (
                patch.object(acp, "CONFIG", profiles),
                patch.object(acp, "CODE_SHA256", acp.package_digest(package)),
                patch.object(acp, "profile_busy", return_value=False),
                patch.object(Path, "home", return_value=home),
                patch.object(acp.platform, "system", return_value="Darwin"),
                patch.object(acp.platform, "machine", return_value="arm64"),
                patch.object(acp, "download", side_effect=download_bridge) as download,
                patch.object(acp, "node_executable", return_value=shutil.which(os.getenv("DOTFILES_TEST_NODE", "node"))),
                patch.object(acp.os, "umask"),
            ):
                acp.main()
                first = settings.read_bytes()
                for folder in (root, work):
                    self.assertEqual((folder / acp.VERSION / "src/browser.mjs").read_bytes(), b"headless\n")
                self.assertEqual((root / "extension/bridge-config.json").read_text(), "existing profile")
                self.assertFalse((work / acp.BROWSER).exists())
                self.assertFalse((work / "runtime-data/session").exists())
                (work / "runtime-data").mkdir(exist_ok=True)
                (work / "runtime-data/session").write_text(work.name)
                acp.main()
                download.assert_called_once()
                self.assertEqual(settings.read_bytes(), first)
                (root / acp.VERSION / "extension/content.js").write_bytes(b"unexpected")
                with self.assertRaisesRegex(SystemExit, "Unexpected Gemini package"):
                    acp.main()
                self.assertEqual(settings.read_bytes(), first)
            data = json.loads(first)
            for folder, label, port in [(root, "Gemini Task", "18769"), (work, "Gemini Task (work)", "18771")]:
                self.assertEqual((folder / "runtime-data/session").read_text(), folder.name)
                entry = data["providerInstances"].pop(folder.name)
                self.assertEqual(entry["displayName"], label)
                self.assertEqual(entry["driver"], "acpRegistry")
                self.assertTrue(entry["enabled"])
                config = entry["config"]
                result = subprocess.check_output(
                    [config["commandPath"], *config["commandArgs"]],
                    env={"GEMINI_WEB_ACP_URL": "https://example.invalid", "GEMINI_WEB_ACP_PORT": "9999"},
                )
                self.assertEqual(json.loads(result), [
                    ["acp"], str(browser), "loopback", "0", "0", None, port,
                    f"com.local.{folder.name}.daemon", "Neon", "high",
                    str(folder / "runtime-data"), str(folder / acp.VERSION / "extension/bridge-config.json"),
                    "2" if folder == work else None, str(folder / acp.VERSION / "src/cli.mjs"),
                ])
            self.assertEqual(data, {"providerInstances": {"codex": {"enabled": True}}, "custom": 1})

    def test_unexpected_browser_code_and_linked_bootstrap_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "extension").mkdir()
            for name in acp.PACKAGE_FILES:
                (root / name).write_text("{}")
            module = root / "src/browser.mjs"
            module.write_bytes(b"original")
            digest = acp.package_digest(root)
            module.write_bytes(b"local changes")
            self.assertNotEqual(digest, acp.package_digest(root))
            self.assertEqual(module.read_bytes(), b"local changes")
            (root / "extension/bridge-config.json").symlink_to(module)
            with self.assertRaisesRegex(SystemExit, "symlink"):
                acp.package_digest(root)

    def test_closed_chrome_can_leave_a_stale_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock = root / "runtime-data/browser-slots/default/SingletonLock"
            lock.parent.mkdir(parents=True)
            lock.symlink_to("sample-host-1234")
            with patch.object(acp.socket, "socket") as sock, patch.object(acp.os, "kill") as kill:
                probe = sock.return_value.__enter__.return_value
                probe.connect_ex.return_value = 61
                kill.side_effect = ProcessLookupError()
                self.assertFalse(acp.profile_busy(root, 18769))
                kill.assert_called_once_with(1234, 0)
                self.assertTrue(lock.is_symlink())
                kill.side_effect = None
                self.assertTrue(acp.profile_busy(root, 18769))
                kill.side_effect = PermissionError()
                self.assertTrue(acp.profile_busy(root, 18769))
                kill.side_effect = ProcessLookupError()
                probe.connect_ex.return_value = 0
                self.assertTrue(acp.profile_busy(root, 18769))

    def test_upgrade_requires_idle_managed_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = home / ".local/share" / acp.PROVIDER
            root.mkdir(parents=True)
            (root / ".dotfiles-version").write_text(f"0.5.5 {acp.CHROME}\n")
            (root / "launcher").write_text("previous")
            with patch.object(acp, "profile_busy", return_value=True), self.assertRaisesRegex(SystemExit, "stop-browser"):
                acp.setup_profile(home, "node", root.name, 18769, cache=home)
            self.assertEqual((root / "launcher").read_text(), "previous")

    def test_invalid_profile_and_conflicting_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "profiles.toml"
            with patch.object(acp, "CONFIG", config):
                for spec in ('"../bad" = 19000', 'work = "19000"', 'work = 65536', 'work = 18769',
                             'work = 18770', 'work = 18771\nother = 18771'):
                    with self.subTest(spec=spec), self.assertRaises(ValueError):
                        config.write_text("[profiles]\n" + spec)
                        acp.profiles()

    def test_invalid_parallel_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "profiles.toml"
            with patch.object(acp, "CONFIG", config):
                for spec in ("default = 0", "default = false", "default = 101", "unknown = 3"):
                    config.write_text("[profiles]\n[parallel]\n" + spec + "\n")
                    with self.subTest(spec=spec), self.assertRaises(ValueError):
                        acp.parallel_limits(acp.profiles())

    def test_rejects_linked_runtime_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = home / ".local/share/gemini-web-acp-work"
            root.mkdir(parents=True)
            (root / "runtime-data").symlink_to(home)
            with self.assertRaisesRegex(SystemExit, "symlink"):
                acp.setup_profile(home, "node", root.name, 18771, cache=home)

    def test_conflicting_provider_is_not_replaced(self):
        existing = {"driver": "other"}
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            acp.register({acp.PROVIDER: existing}, acp.profiles(), Path("/new"))
        self.assertEqual(existing, {"driver": "other"})

    def test_corrupt_package_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(acp.subprocess, "run"):
            archive = Path(tmp) / "bridge.tar.gz"
            archive.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                acp.download("https://example.invalid/", archive, acp.BRIDGE_SHA256)


if __name__ == "__main__":
    unittest.main()
