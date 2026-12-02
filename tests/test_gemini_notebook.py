import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/gemini_notebook.py"


class NotebookTest(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SCRIPT.is_file(), "Notebook command is missing")
        spec = importlib.util.spec_from_file_location("gemini_notebook", SCRIPT)
        self.app = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.app)

    def test_project_clients_launch_the_shared_command(self):
        for path in [".mcp.json", ".agents/mcp_config.json", ".devin/mcp_config.json"]:
            entry = json.loads((ROOT / path).read_text())["mcpServers"]["gemini-notebook-api"]
            self.assertEqual([entry["command"], *entry["args"]], ["gemini-notebook", "stdio"])

    def test_upload_polls_same_source_without_resubmitting(self):
        calls = []
        name = "notebooks/test/sources/doc"

        def request(method, path, headers, body=None):
            calls.append((method, path))
            if method == "POST":
                self.assertEqual(body.read(), b"fixture")
                self.assertEqual(headers["Content-Type"], "application/pdf")
                return {"source": {"name": name, "state": "PROCESSING"}}
            return {"name": name, "state": "ACTIVE"}

        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "a & b.pdf"
            file.write_bytes(b"fixture")
            with patch.object(self.app, "request", request), patch.object(self.app.time, "sleep"), redirect_stdout(io.StringIO()):
                self.app.upload("notebooks/test", file, {})
        self.assertEqual(calls, [
            ("POST", "/upload/v1/notebooks/test/sources:upload?uploadType=media&source.displayName=a+%26+b.pdf"),
            ("GET", "/v1/" + name),
        ])

    def test_check_validates_personal_access_before_tool_discovery(self):
        with patch.object(self.app, "request", side_effect=ValueError("HTTP 403")) as request:
            with self.assertRaisesRegex(ValueError, "403"):
                self.app.check_connection({})
        request.assert_called_once_with("GET", "/v1/notebooks?pageSize=1", {})

    def test_stdio_uses_negotiated_version_and_authenticates_tool_calls(self):
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "list_notebooks", "arguments": {"pageSize": 1}}},
        ]
        replies = [
            {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}},
            None, {"jsonrpc": "2.0", "id": 2, "result": {"content": []}},
        ]
        stdin = io.StringIO("".join(json.dumps(x) + "\n" for x in messages))
        stdout = io.StringIO()
        with patch.object(self.app, "request", side_effect=replies) as post:
            with patch.object(self.app, "auth_headers", return_value={"Authorization": "Bearer fixture"}):
                self.app.serve_stdio(stdin, stdout)
        self.assertEqual([json.loads(line) for line in stdout.getvalue().splitlines()], [replies[0], replies[2]])
        method, path, headers, body = post.call_args.args
        self.assertEqual((method, path), ("POST", "/mcp"))
        self.assertEqual(headers["MCP-Protocol-Version"], "2025-03-26")
        self.assertEqual(headers["Mcp-Name"], "list_notebooks")
        self.assertEqual(headers["Authorization"], "Bearer fixture")
        self.assertEqual(json.loads(body), messages[2])

    def test_failure_is_reported(self):
        source = {"name": "notebooks/test/sources/doc", "state": "FAILED"}
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "f.pdf"
            file.touch()
            with patch.object(self.app, "request", return_value={"source": source}), self.assertRaisesRegex(ValueError, "FAILED"):
                self.app.upload("notebooks/test", file, {})


if __name__ == "__main__":
    unittest.main()
