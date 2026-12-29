import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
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
            (root / ".dotfiles-version").write_text(f"{acp.VERSION} {acp.CHROME}\n")
            browser = root / acp.BROWSER
            browser.parent.mkdir(parents=True)
            browser.touch(mode=0o700)
            (root / "src/cli.mjs").write_text("""
const e = process.env;
console.log(JSON.stringify([process.argv.slice(2), e.GEMINI_WEB_ACP_BROWSER_BIN,
  e.GEMINI_WEB_ACP_TOOL_TRANSPORT, e.GEMINI_WEB_ACP_NATIVE_MCP,
  e.GEMINI_WEB_ACP_AUTO_BOOTSTRAP, e.GEMINI_WEB_ACP_URL]));
""")
            with (
                patch.object(Path, "home", return_value=home),
                patch.object(acp.platform, "system", return_value="Darwin"),
                patch.object(acp.platform, "machine", return_value="arm64"),
                patch.object(acp, "CONTENT_SHA256", hashlib.sha256(b"patched").hexdigest()),
                patch.object(acp, "node_executable", return_value=shutil.which(os.getenv("DOTFILES_TEST_NODE", "node"))),
                patch.object(acp.os, "umask"),
            ):
                acp.main()
                first = settings.read_bytes()
                acp.main()
                self.assertEqual(settings.read_bytes(), first)
                content.write_bytes(b"unpatched")
                with self.assertRaisesRegex(SystemExit, "Unexpected Gemini extension"):
                    acp.main()
                self.assertEqual(settings.read_bytes(), first)
            data = json.loads(first)
            entry = data["providerInstances"].pop("gemini-web-acp")
            self.assertEqual(data, {"providerInstances": {"codex": {"enabled": True}}, "custom": 1})
            self.assertEqual(entry["driver"], "acpRegistry")
            self.assertTrue(entry["enabled"])
            config = entry["config"]
            result = subprocess.check_output(
                [config["commandPath"], *config["commandArgs"]], env={"GEMINI_WEB_ACP_URL": "https://example.invalid"}
            )
            self.assertEqual(json.loads(result), [["acp"], str(browser), "loopback", "0", "0", None])

    def test_conflicting_provider_is_not_replaced(self):
        existing = {"driver": "other"}
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            acp.register({acp.PROVIDER: existing}, Path("/new"))
        self.assertEqual(existing, {"driver": "other"})

    def test_corrupt_package_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(acp.subprocess, "run"):
            archive = Path(tmp) / "bridge.tar.gz"
            archive.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                acp.download("https://example.invalid/", archive, acp.BRIDGE_SHA256)


if __name__ == "__main__":
    unittest.main()
