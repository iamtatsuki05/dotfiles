from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import gemini_task_web as web
from gemini_task_web import chrome

APP = "Gemini Task On Mac 2"
IDENTITY = "f" * 64
URL = "https://mac.example.invalid/mcp"


class TestChrome(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        mock = patch.object(web, "endpoint", return_value=URL)
        mock.start()
        self.addCleanup(mock.stop)

    def call(self, *args):
        return web.dispatch(web.parse(list(args)))

    def test_native_setup_is_scoped(self):
        info = self.call("chrome-setup")
        self.assertEqual(self.call("chrome-setup"), info)
        manifest = json.loads(Path(info["host"]).read_text())
        extension = json.loads((Path(info["extension"]) / "manifest.json").read_text())
        self.assertEqual(manifest["allowed_origins"], [chrome.ORIGIN])
        self.assertEqual(set(extension["permissions"]), {"nativeMessaging", "scripting"})
        self.assertEqual(extension["host_permissions"], ["https://gemini.google.com/*"])
        self.assertFalse(extension.get("content_scripts"))
        self.assertFalse(extension.get("externally_connectable"))
        self.call("chrome-setup", "--remove")
        self.assertFalse(Path(info["host"]).exists())

    def test_browser_login_and_run(self):
        with patch.object(chrome, "request", return_value={"identity": IDENTITY, "status": "ok",
                                                          "extension_version": chrome.MANIFEST["version"]}) as call:
            self.call("login", "--chrome", APP)
            self.assertEqual(call.call_args.args[0]["endpoint"], URL)
            self.assertEqual(self.call("accounts")["accounts"], ["personal"])
            self.assertEqual(self.call("status")["backend"], "chrome")
            with patch.object(web, "request", side_effect=AssertionError("storage login")):
                self.call("run", "hello")
                data = call.call_args.args[0]
                self.assertEqual((data["model"], data["effort"]), ("neon", "high"))
                self.assertEqual((data["identity"], data["app"]), (IDENTITY, APP))
                self.assertNotIn("state", data)
                self.call("run", "--dry-run", "secret")
                self.assertEqual(call.call_args.args[0]["prompt"], "")
                self.call("usage")
                self.assertEqual(call.call_args.args[0]["command"], "usage")
            saved = list(self.home.rglob("chrome.json"))
            self.assertEqual(len(saved), 1)
            self.assertEqual(set(json.loads(saved[0].read_text())), {"identity", "app", "user"})
            self.assertFalse(list(self.home.rglob("storage-state.json")))

    def test_failed_login_and_conflicts(self):
        with patch.object(chrome, "request", return_value={"error": "no connector"}):
            self.assertIn("error", self.call("login", "--chrome", APP))
        self.assertEqual(self.call("accounts")["accounts"], [])
        with patch.object(chrome, "request", return_value={"identity": IDENTITY, "status": "ok"}):
            with self.assertRaises(ValueError):
                self.call("login", "--chrome", APP, "--email", "other@example.invalid")
            self.call("login", "--chrome", APP)
            with self.assertRaises(ValueError):
                self.call("login", "--storage-state", "unused")
        with self.assertRaises(ValueError):
            self.call("login", "--chrome", APP, "--storage-state", "unused")

    def test_missing_host(self):
        with self.assertRaisesRegex(ValueError, "Chrome"):
            chrome.request({"command": "usage"})

    def test_outdated_extension_never_gets_a_prompt(self):
        with patch.object(chrome, "request", return_value={"identity": IDENTITY, "status": "ok"}) as call:
            self.call("login", "--chrome", APP)
            call.reset_mock()
            with self.assertRaisesRegex(ValueError, "reload"):
                self.call("run", "test")
            call.assert_called_once_with({"command": "status"})

    def test_status_checks_actual_extension_version(self):
        with patch.object(chrome, "request", return_value={"extension_version": chrome.MANIFEST["version"]}):
            self.assertTrue(chrome.status()["connected"])
            self.assertFalse(chrome.status()["reload_required"])
        with patch.object(chrome, "request", return_value={"error": "old extension"}):
            self.assertTrue(chrome.status()["reload_required"])

    def test_native_roundtrip_does_not_mix_two_replies(self):
        # Use a short private path so macOS's sockaddr_un length is not exceeded.
        with tempfile.TemporaryDirectory(dir="/tmp") as home:
            with patch.dict(os.environ, HOME=home):
                process = subprocess.Popen(
                    [sys.executable, "-I", chrome.__file__, chrome.ORIGIN],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                try:
                    for _ in range(100):
                        if chrome.socket_path().is_socket() or process.poll() is not None:
                            break
                        time.sleep(0.02)
                    if process.poll() is not None:
                        self.fail(process.stderr.read().decode())
                    self.assertTrue(chrome.socket_path().is_socket())
                    self.assertEqual(chrome.socket_path().stat().st_mode & 0o077, 0)
                    with socket.socket(socket.AF_UNIX) as cancelled:
                        cancelled.connect(str(chrome.socket_path()))
                        cancelled.sendall(chrome.frame({"command": "run"}))
                        token = chrome.receive(process.stdout)["id"]
                    process.stdin.write(chrome.frame({"id": token, "ready": True}))
                    process.stdin.flush()
                    self.assertEqual(chrome.receive(process.stdout), {"id": token, "proceed": False})

                    with socket.socket(socket.AF_UNIX) as active, web.slot(self.home) as locks:
                        active.connect(str(chrome.socket_path()))
                        active.sendall(chrome.frame({"command": "run"}))
                        token = chrome.receive(process.stdout)["id"]
                        process.stdin.write(chrome.frame({"id": token, "ready": True}))
                        process.stdin.flush()
                        with active.makefile("rb") as stream:
                            self.assertEqual(chrome.receive(stream), {"ready": True})
                        socket.send_fds(active, [b"run"], locks)
                        self.assertEqual(chrome.receive(process.stdout), {"id": token, "proceed": True})
                    self.assertEqual(web.status(self.home)["running"], 1)
                    process.stdin.write(chrome.frame({"id": token, "result": {"status": "completed"}}))
                    process.stdin.flush()
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        jobs = [pool.submit(chrome.request, {"command": "usage", "user": n}) for n in range(2)]
                        incoming = [chrome.receive(process.stdout) for _ in jobs]
                        for message in reversed(incoming):
                            value = {"担当": message["request"]["user"]}
                            process.stdin.write(chrome.frame({"id": message["id"], "result": value}))
                        process.stdin.flush()
                        self.assertEqual([j.result(timeout=3) for j in jobs], [{"担当": 0}, {"担当": 1}])
                    self.assertEqual(web.status(self.home)["running"], 0)
                    process.stdin.close()
                    self.assertEqual(process.wait(timeout=3), 0)
                    self.assertFalse(chrome.socket_path().exists())
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=4)
                    for stream in (process.stdin, process.stdout, process.stderr):
                        stream.close()


if __name__ == "__main__":
    unittest.main()
