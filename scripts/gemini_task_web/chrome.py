#!/usr/bin/python3 -I
"""Chrome Native Messaging host and client. Only the local macOS user can connect."""

import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import struct
import sys
import threading
import uuid


NAME = "io.dotfiles.gemini_task"
EXTENSION = Path(__file__).resolve().parent / "extension"
MANIFEST = json.loads((EXTENSION / "manifest.json").read_text())
KEY = MANIFEST["key"]
EXTENSION_ID = "".join("abcdefghijklmnop"[int(digit, 16)] for digit in
                       hashlib.sha256(base64.b64decode(KEY)).hexdigest()[:32])
ORIGIN = f"chrome-extension://{EXTENSION_ID}/"
MAX_BYTES = 1024 * 1024


def setup(remove):
    directory = Path.home() / "Library/Application Support/Google/Chrome/NativeMessagingHosts"
    host = directory / f"{NAME}.json"
    data = {"name": NAME, "description": "Gemini Task CLI for this Mac", "path": str(Path(__file__).resolve()),
            "type": "stdio", "allowed_origins": [ORIGIN]}
    if host.is_symlink() or (host.exists() and json.loads(host.read_text()) != data):
        raise ValueError(f"refusing to replace a different native host: {host}")
    if remove:
        host.unlink(missing_ok=True)
        return {"status": "removed"}
    if not host.exists():
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with host.open("x") as f:
            json.dump(data, f)
    return {"host": str(host), "extension": str(EXTENSION), "extension_id": EXTENSION_ID}


def socket_path():
    return Path.home() / ".config/gemini-task/chrome.sock"


def status():
    try:
        reply = request({"command": "status"})
    except ValueError as error:
        return {"connected": False, "error": str(error)}
    version = reply.get("extension_version")
    return {"connected": bool(version), "extension_version": version,
            "reload_required": version != MANIFEST["version"]}


def frame(data):
    payload = json.dumps(data, ensure_ascii=False).encode()
    if len(payload) > MAX_BYTES:
        raise ValueError("message exceeds Chrome's 1 MiB limit")
    return struct.pack("=I", len(payload)) + payload


def receive(stream):
    header = stream.read(4)
    if len(header) != 4:
        raise EOFError
    size, = struct.unpack("=I", header)
    if not 0 < size <= MAX_BYTES:
        raise ValueError("invalid message size")
    payload = stream.read(size)
    if len(payload) != size:
        raise EOFError
    return json.loads(payload)


def request(data, locks=()):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout({"run": 1900, "status": 3}.get(data["command"], 90))
        try:
            conn.connect(str(socket_path()))
        except (FileNotFoundError, ConnectionRefusedError) as exc:
            raise ValueError("Chrome is not connected. Load Gemini Task on Mac · CLI, then click its icon.") from exc
        approved = False
        try:
            conn.sendall(frame(data))
            with conn.makefile("rb") as stream:
                reply = receive(stream)
                if reply == {"ready": True}:
                    if data["command"] != "run" or data.get("dry_run") or len(locks) != 2:
                        raise ValueError("unexpected Chrome submission request")
                    # A process killed after dispatch must not free the active account slot.
                    approved = True
                    socket.send_fds(conn, [b"run"], locks)
                    reply = receive(stream)
                return reply
        except (EOFError, OSError, KeyboardInterrupt):
            if approved:
                return {"status": "outcome_unknown", "error": "Chrome disconnected; check Gemini before retrying"}
            return {"status": "not_sent", "error": "Chrome disconnected before submission"}


def serve():
    os.umask(0o077)
    path = socket_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.is_symlink() or stat.S_IMODE(path.parent.stat().st_mode) & 0o077:
        raise ValueError("private Gemini Task directory required")
    pending = {}
    writer = threading.Lock()
    stopping = threading.Event()

    def send(message):
        with writer:
            sys.stdout.buffer.write(frame(message))
            sys.stdout.buffer.flush()

    with (path.parent / "chrome.lock").open("a") as lock, socket.socket(socket.AF_UNIX) as server:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if path.exists() and not path.is_socket():
            raise ValueError("unexpected file at Chrome socket path")
        path.unlink(missing_ok=True)
        server.bind(str(path))
        server.listen()

        def forward():
            while not stopping.is_set():
                try:
                    peer, _ = server.accept()
                except OSError:
                    if stopping.is_set():
                        return
                    raise
                try:
                    peer.settimeout(5)
                    with peer.makefile("rb") as stream:
                        data = receive(stream)
                    request_id = uuid.uuid4().hex
                    pending[request_id] = (peer, [])
                    send({"id": request_id, "request": data})
                except (EOFError, ValueError, OSError):
                    peer.close()

        reader = threading.Thread(target=forward, daemon=True)
        reader.start()
        try:
            while True:
                reply = receive(sys.stdin.buffer)
                request_id = reply["id"]
                if request_id not in pending:
                    continue
                peer, locks = pending[request_id]
                if reply.get("ready") and not locks:
                    try:
                        peer.sendall(frame({"ready": True}))
                        marker, fds, _, _ = socket.recv_fds(peer, 3, 2)
                        locks.extend(fds)
                        proceed = marker == b"run" and len(locks) == 2
                    except OSError:
                        proceed = False
                    send({"id": request_id, "proceed": proceed})
                    if proceed:
                        continue
                del pending[request_id]
                for fd in locks:
                    os.close(fd)
                with peer:
                    if "result" in reply:
                        try:
                            peer.sendall(frame(reply["result"]))
                        except OSError:
                            pass
        except EOFError:
            pass
        finally:
            stopping.set()
            path.unlink(missing_ok=True)
            server.close()
            reader.join(timeout=1)


if __name__ == "__main__":
    if sys.argv[1:] != [ORIGIN]:
        raise SystemExit("Expected the Gemini Task Chrome extension")
    serve()
