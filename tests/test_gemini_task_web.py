import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "scripts/gemini-task"
sys.path.insert(0, str(ROOT / "scripts"))
import gemini_task_web as web


class TestGeminiTaskWeb(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.profile = self.home / ".config/gemini-task/accounts/personal"
        self.profile.mkdir(mode=0o700, parents=True)
        self.state = self.profile / "storage-state.json"
        self.state.write_text("{}")
        self.state.chmod(0o600)
        env = patch.dict(os.environ, HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)

    def call(self, *args):
        return subprocess.run([str(BIN), *args, "--json"], timeout=10, input="", text=True, capture_output=True)

    def test_account_isolation(self):
        self.assertEqual(json.loads(self.call("accounts").stdout)["accounts"], ["personal"])
        for name in ("other", "../personal", ".", ""):
            with self.subTest(name=name):
                result = self.call("usage", "--account", name)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("error", json.loads(result.stdout))
        self.state.chmod(0o644)
        self.assertNotEqual(self.call("models").returncode, 0)

    def test_status_is_local_even_before_login(self):
        result = self.call("status", "--account", "first")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {
            "account": "first", "configured": False, "bridge_running": False,
            "running": 0, "parallel": 1,
        })
        self.assertFalse((self.profile.parent / "first").exists())

    def test_flags(self):
        with patch.object(web, "endpoint", return_value="https://example.invalid/mcp"), \
                patch.object(web, "request", return_value={}) as send:
            web.dispatch(web.parse(["run", "prompt"]))
            self.assertEqual(send.call_args.args[0]["model"], "neon")
            self.assertEqual(send.call_args.args[0]["effort"], "high")
            with patch("sys.stdin", io.StringIO("from stdin\n")):
                web.dispatch(web.parse(["run", "--effort", "medium", "--model", "helium"]))
            args = send.call_args.args[0]
            self.assertEqual((args["model"], args["effort"], args["prompt"]), ("helium", "medium", "from stdin\n"))
            self.assertFalse(args["dry_run"])
            web.dispatch(web.parse(["run", "--dry-run", "do not send this"]))
            self.assertTrue(send.call_args.args[0]["dry_run"])
            self.assertEqual(send.call_args.args[0]["prompt"], "")

    def test_empty_prompt_and_missing_bridge(self):
        self.assertNotEqual(self.call("run").returncode, 0)
        self.assertNotEqual(self.call("run", "test").returncode, 0)
        invalid = self.call("run", "--effort", "invalid", "test")
        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn("error", json.loads(invalid.stdout))

    def test_login_is_private_and_does_not_modify_source(self):
        source = self.home / "state.json"
        data = {
            "cookies": [{"domain": "gemini.google.com", "name": "test"}, {"domain": "other.invalid"}],
            "geminiWeb2api": {"authUser": 1, "email": "user@example.invalid", "oauth": {"refreshToken": "fixture"}},
            "origins": [{"origin": "https://other.invalid"}],
        }
        source.write_text(json.dumps(data))
        with patch.object(web, "request", return_value={"error": "expired"}):
            self.assertIn("error", web.login(self.profile, source))
        self.assertEqual(self.state.read_text(), "{}")
        with patch.object(web, "request", return_value={"status": "ok"}):
            web.login(self.profile, source)
        self.assertEqual(json.loads(source.read_text()), data)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(self.state.read_text()), {
            "cookies": data["cookies"][:1], "geminiWeb2api": {"authUser": 1, "email": "user@example.invalid"},
        })

    def test_login_requires_identity(self):
        source = self.home / "session.json"
        source.write_text(json.dumps({"cookies": [{"domain": "gemini.google.com"}]}))
        with patch.object(web, "request", return_value={"status": "ok"}) as send:
            with self.assertRaisesRegex(ValueError, "email"):
                web.login(self.profile, source)
            send.assert_not_called()

    def test_parent_termination_keeps_slot_until_client_exits(self):
        child = self.home / "client"
        child.write_text("""#!/usr/bin/env python3
import pathlib, signal, sys, time
def stop(*args):
    pathlib.Path("stopping").touch()
    time.sleep(0.5)
    sys.exit(1)
signal.signal(signal.SIGTERM, stop)
sys.stdin.read()
pathlib.Path("ready").touch()
time.sleep(5)
""")
        child.chmod(0o700)
        script = f"""
import sys
sys.path.insert(0, {str(ROOT / "scripts")!r})
import gemini_task_web as web
web.binary = lambda: {str(child)!r}
web.endpoint = lambda: "https://example.invalid/mcp"
sys.exit(web.main(["run", "--json", "dummy"]))
"""
        with subprocess.Popen([sys.executable, "-B", "-c", script], cwd=self.home,
                              stdout=subprocess.PIPE, text=True) as process:
            for marker in ("ready", "stopping"):
                deadline = time.monotonic() + 3
                while not (self.home / marker).exists():
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.02)
                if marker == "ready":
                    process.terminate()
            self.assertEqual(web.status(self.profile)["running"], 1)
            output, _ = process.communicate(timeout=3)
            self.assertEqual(json.loads(output)["status"], "outcome_unknown")
            self.assertEqual(web.status(self.profile)["running"], 0)

    def test_account_limit_is_local(self):
        other = self.profile.parent / "second"
        other.mkdir()
        with web.slot(self.profile), web.slot(other):
            self.assertEqual(web.status(self.profile)["running"], 1)
            self.assertEqual(web.status(other)["running"], 1)
        with patch.object(web, "request", return_value={"status": "ok"}) as send:
            other_state = other / "storage-state.json"
            other_state.write_text("{}")
            other_state.chmod(0o600)
            web.dispatch(web.parse(["usage", "--account", "second"]))
            self.assertEqual(send.call_args.args[0]["state"], str(other_state))

    def test_parallel_limit(self):
        with web.slot(self.profile):
            with self.assertRaisesRegex(ValueError, "busy"):
                with web.slot(self.profile):
                    self.fail("admitted a second task")
            self.assertNotEqual(self.call("limit", "--parallel", "2").returncode, 0)
        self.assertEqual(self.call("limit", "--parallel", "2").returncode, 0)
        with web.slot(self.profile), web.slot(self.profile):
            self.assertEqual(json.loads(self.call("status").stdout)["running"], 2)
        self.assertEqual(json.loads(self.call("status").stdout)["running"], 0)
        self.assertNotEqual(self.call("limit", "--parallel", "0").returncode, 0)


if __name__ == "__main__":
    unittest.main()
