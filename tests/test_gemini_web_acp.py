import hashlib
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
            (root / "src").mkdir(parents=True)
            (root / "extension").mkdir()
            content = root / "extension/content.js"
            content.write_bytes(b"patched")
            (root / "src/browser.mjs").write_bytes(b"original\n")
            browser_patch = home / "browser.patch"
            browser_patch.write_text("--- browser.mjs\n+++ browser.mjs\n@@ -1 +1 @@\n-original\n+headless\n")
            (root / ".dotfiles-version").write_text(f"{acp.VERSION} {acp.CHROME}\n")
            browser = root / acp.BROWSER
            browser.parent.mkdir(parents=True)
            browser.touch(mode=0o700)
            (root / "src/cli.mjs").write_text("""
const e = process.env;
console.log(JSON.stringify([process.argv.slice(2), e.GEMINI_WEB_ACP_BROWSER_BIN,
  e.GEMINI_WEB_ACP_TOOL_TRANSPORT, e.GEMINI_WEB_ACP_NATIVE_MCP,
  e.GEMINI_WEB_ACP_AUTO_BOOTSTRAP, e.GEMINI_WEB_ACP_URL,
  e.GEMINI_WEB_ACP_PORT, e.GEMINI_WEB_ACP_LAUNCHD_LABEL, process.argv[1]]));
""")
            profiles = home / "profiles.toml"
            profiles.write_text("[profiles]\nwork = 18771\n")
            work = root.with_name("gemini-web-acp-work")
            (root / "runtime-data").mkdir()
            (root / "runtime-data/session").write_text(root.name)

            upstream = home / "upstream.tar.gz"
            with tarfile.open(upstream, "w:gz") as bundle:
                for subdir in ("src", "extension"):
                    bundle.add(root / subdir, arcname=f"gemini-web-acp-v{acp.VERSION}/{subdir}")

            def download_bridge(url, archive, digest):
                self.assertEqual(digest, acp.BRIDGE_SHA256)
                shutil.copyfile(upstream, archive)

            with (
                patch.object(acp, "CONFIG", profiles),
                patch.object(acp, "BROWSER_PATCH", browser_patch),
                patch.object(acp, "UPSTREAM_BROWSER_SHA256", hashlib.sha256(b"original\n").hexdigest()),
                patch.object(acp, "HEADLESS_BROWSER_SHA256", hashlib.sha256(b"headless\n").hexdigest()),
                patch.object(Path, "home", return_value=home),
                patch.object(acp.platform, "system", return_value="Darwin"),
                patch.object(acp.platform, "machine", return_value="arm64"),
                patch.object(acp, "CONTENT_SHA256", hashlib.sha256(b"patched").hexdigest()),
                patch.object(acp, "download", side_effect=download_bridge) as download,
                patch.object(acp, "patch_extension"),
                patch.object(acp, "node_executable", return_value=shutil.which(os.getenv("DOTFILES_TEST_NODE", "node"))),
                patch.object(acp.os, "umask"),
            ):
                acp.main()
                first = settings.read_bytes()
                for folder in (root, work):
                    self.assertEqual((folder / "src/browser.mjs").read_bytes(), b"headless\n")
                self.assertFalse((work / acp.BROWSER).exists())
                self.assertFalse((work / "runtime-data/session").exists())
                (work / "runtime-data").mkdir(exist_ok=True)
                (work / "runtime-data/session").write_text(work.name)
                acp.main()
                download.assert_called_once()
                self.assertEqual(settings.read_bytes(), first)
                content.write_bytes(b"unpatched")
                with self.assertRaisesRegex(SystemExit, "Unexpected Gemini extension"):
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
                    f"com.local.{folder.name}.daemon", str(folder / "src/cli.mjs"),
                ])
            self.assertEqual(data, {"providerInstances": {"codex": {"enabled": True}}, "custom": 1})

    def test_browser_patch_does_not_overwrite_unexpected_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp) / "browser.mjs"
            module.write_bytes(b"local changes")
            with self.assertRaisesRegex(SystemExit, "Unexpected Gemini browser module"):
                acp.patch_browser(module)
            with (
                patch.object(acp, "UPSTREAM_BROWSER_SHA256", hashlib.sha256(module.read_bytes()).hexdigest()),
                patch.object(acp.subprocess, "check_output", return_value=b"wrong patch"),
                self.assertRaisesRegex(SystemExit, "Unexpected headless browser patch result"),
            ):
                acp.patch_browser(module)
            self.assertEqual(module.read_bytes(), b"local changes")

    def test_invalid_profile_and_conflicting_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "profiles.toml"
            with patch.object(acp, "CONFIG", config):
                for spec in ('"../bad" = 19000', 'work = "19000"', 'work = 65536', 'work = 18769',
                             'work = 18770', 'work = 18771\nother = 18771'):
                    with self.subTest(spec=spec), self.assertRaises(ValueError):
                        config.write_text("[profiles]\n" + spec)
                        acp.profiles()

    def test_rejects_linked_runtime_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = home / ".local/share/gemini-web-acp-work"
            root.mkdir(parents=True)
            (root / "runtime-data").symlink_to(home)
            with self.assertRaisesRegex(SystemExit, "symlink"):
                acp.setup_profile(home, "node", root.name, 18771)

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
