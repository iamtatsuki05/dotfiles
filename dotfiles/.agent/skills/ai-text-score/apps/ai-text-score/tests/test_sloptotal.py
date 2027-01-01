from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from ai_text_score.sloptotal import SloptotalError, sloptotal_score


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("ai_text_score.sloptotal.time.sleep", lambda _s: None)


class Server:
    def __init__(self, script: list[tuple[int, dict[str, Any]]]) -> None:
        self.requests: list[tuple[str, str]] = []
        requests = self.requests

        class Handler(BaseHTTPRequestHandler):
            def _respond(self) -> None:
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                requests.append((self.command, self.path))
                status, body = script[len(requests) - 1]
                payload = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST = _respond

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def make_server() -> Iterator[Any]:
    servers: list[Server] = []

    def make(script: list[tuple[int, dict[str, Any]]]) -> Server:
        servers.append(Server(script))
        return servers[-1]

    yield make
    for s in servers:
        s.stop()


def test_polls_ticket_without_resending_post(make_server: Any) -> None:
    server = make_server(
        [
            (429, {"retry_after": 0}),
            (202, {"ticket_id": "abc", "retry_after": 0}),
            (202, {}),
            (202, {}),
            (200, {"overall_score": 61.234}),
        ]
    )
    assert sloptotal_score(server.url, "text") == 61.2
    assert server.requests == [
        ("POST", "/api/analyze"),
        ("POST", "/api/analyze"),
        ("GET", "/api/queue/ticket/abc"),
        ("GET", "/api/queue/ticket/abc"),
        ("GET", "/api/queue/ticket/abc"),
    ]


def test_202_without_ticket_raises(make_server: Any) -> None:
    server = make_server([(202, {})])
    with pytest.raises(SloptotalError, match="ticket_id"):
        sloptotal_score(server.url, "text")


def test_http_error_raises(make_server: Any) -> None:
    server = make_server([(500, {"error": "boom"})])
    with pytest.raises(SloptotalError, match="HTTP 500"):
        sloptotal_score(server.url, "text")


def test_server_down_raises(make_server: Any) -> None:
    server = make_server([])
    server.stop()
    with pytest.raises(SloptotalError):
        sloptotal_score(server.url, "text")
