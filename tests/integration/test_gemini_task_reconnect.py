# /// script
# requires-python = ">=3.11"
# dependencies = ["fastmcp==4.2.7"]
# ///
"""Run with uv run --script tests/integration/test_gemini_task_reconnect.py."""

import http.client
import json
import os
from pathlib import Path
import pty
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from fastmcp import FastMCP


def call_tool(uds, session_id, name, arguments=None):
    conn = http.client.HTTPConnection("localhost", timeout=5)
    conn.sock = socket.socket(socket.AF_UNIX)
    conn.sock.settimeout(5)
    try:
        conn.sock.connect(str(uds))
        conn.request("POST", "/mcp", json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        }), {
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25", "Mcp-Session-Id": session_id,
        })
        response = conn.getresponse()
        return response.status, json.loads(response.read())
    finally:
        conn.close()


class TestDevelopmentReconnect(unittest.TestCase):
    def test_config_after_bridge_restart(self):
        bridge = Path(__file__).resolve().parents[2] / "scripts/gemini_task_bridge.py"
        with tempfile.TemporaryDirectory(dir="/tmp") as temp:
            uds = Path(temp) / "bridge.sock"
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            try:
                process = subprocess.Popen(
                    [sys.executable, str(bridge), "localhost", str(uds), "--dev",
                     sys.executable, str(Path(__file__).resolve())],
                    cwd=temp, stdin=slave, stdout=subprocess.DEVNULL,
                )
            finally:
                os.close(slave)
            try:
                deadline = time.monotonic() + 20
                while True:
                    try:
                        status, body = call_tool(uds, "previous-bridge-session", "get_config")
                        break
                    except (FileNotFoundError, ConnectionRefusedError):
                        if process.poll() is not None or time.monotonic() >= deadline:
                            self.fail("Development bridge did not start")
                        time.sleep(0.05)
                self.assertEqual(status, 200)
                content = body["result"]["content"][0]["text"]
                self.assertIn("Mode: --dev", content)
                self.assertIn("start_process", content)
                self.assertIn("Ghostty", content)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise


    def test_yolo_runs_commands_without_terminal(self):
        bridge = Path(__file__).resolve().parents[2] / "scripts/gemini_task_bridge.py"
        with tempfile.TemporaryDirectory(dir="/tmp") as temp:
            uds = Path(temp) / "bridge.sock"
            process = subprocess.Popen(
                [sys.executable, str(bridge), "localhost", str(uds), "--dev", "--yolo",
                 sys.executable, str(Path(__file__).resolve())],
                cwd=temp, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            )
            try:
                deadline = time.monotonic() + 20
                while True:
                    try:
                        status, body = call_tool(uds, "previous-bridge-session", "start_process",
                                                 {"command": "git status"})
                        break
                    except (FileNotFoundError, ConnectionRefusedError):
                        if process.poll() is not None or time.monotonic() >= deadline:
                            self.fail("Unattended development bridge did not start")
                        time.sleep(0.05)
                self.assertEqual(status, 200)
                self.assertEqual(body["result"]["content"][0]["text"], "ran git status")
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise


if __name__ == "__main__":
    if sys.argv[1:] == ["--no-onboarding"]:
        fixture = FastMCP("Test backend")

        @fixture.tool
        def get_config() -> str:
            return "test backend"

        @fixture.tool
        def start_process(command: str) -> str:
            return f"ran {command}"

        fixture.run(show_banner=False)
    else:
        unittest.main()
