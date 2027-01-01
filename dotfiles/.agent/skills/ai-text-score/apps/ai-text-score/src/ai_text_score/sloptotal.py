"""Optional second opinion from a running sloptotal server."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

TIMEOUT_S = 600
MAX_RETRIES_429 = 20
DEFAULT_WAIT_S = 3.0


class SloptotalError(RuntimeError):
    pass


def _call(url: str, method: str, path: str, body: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(
        url.rstrip("/") + path,
        method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw or b"{}")
        except ValueError:  # error pages from proxies are HTML
            return e.code, {"body": raw[:200].decode(errors="replace")}
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise SloptotalError(f"{method} {path} failed: {e}") from e


def sloptotal_score(url: str, text: str) -> float:
    st, d = _call(url, "POST", "/api/analyze", {"text": text})
    for _ in range(MAX_RETRIES_429):
        if st != 429:
            break
        time.sleep(d.get("retry_after", DEFAULT_WAIT_S))
        st, d = _call(url, "POST", "/api/analyze", {"text": text})
    ticket = d.get("ticket_id")  # only the first 202 carries it; later 202 polls do not
    if st == 202 and not ticket:
        raise SloptotalError("queued response without ticket_id")
    deadline = time.monotonic() + TIMEOUT_S
    while st == 202:
        if time.monotonic() > deadline:
            raise SloptotalError(f"ticket {ticket} still queued after {TIMEOUT_S} s")
        time.sleep(d.get("retry_after", DEFAULT_WAIT_S))
        st, d = _call(url, "GET", f"/api/queue/ticket/{ticket}")
    if st != 200:
        raise SloptotalError(f"HTTP {st}: {str(d)[:200]}")
    try:
        return round(float(d["overall_score"]), 1)
    except (KeyError, TypeError, ValueError) as e:
        raise SloptotalError(f"bad response: {str(d)[:200]}") from e
