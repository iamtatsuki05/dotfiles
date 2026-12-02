#!/usr/bin/env python3
"""Connect to the Gemini Notebook API with a dedicated personal ADC profile."""

import argparse
import http.client
import json
import mimetypes
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlencode


HOST = "notebook.googleapis.com"
PROFILE = Path.home() / ".config/gemini-notebook/gcloud"


def auth_headers():
    credentials = PROFILE / "application_default_credentials.json"
    if not credentials.is_file():
        raise ValueError("Set up Notebook credentials first (docs/ai-agents.md).")
    project = json.loads(credentials.read_text()).get("quota_project_id")
    if not project:
        raise ValueError("Set the quota project on the dedicated Notebook credentials.")
    token = subprocess.check_output(
        ["gcloud", "auth", "application-default", "print-access-token"],
        env={**os.environ, "CLOUDSDK_CONFIG": str(PROFILE), "GOOGLE_APPLICATION_CREDENTIALS": str(credentials)},
        text=True,
    ).strip()
    return {"Authorization": f"Bearer {token}", "x-goog-user-project": project}


def request(method, path, headers, body=None):
    connection = http.client.HTTPSConnection(HOST, timeout=120)
    try:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()
        if response.status in (202, 204) and not data:
            return None
        if response.status != 200:
            raise ValueError(f"Notebook API HTTP {response.status}: {data.decode(errors='replace')[:1500]}")
        return json.loads(data)
    finally:
        connection.close()


def serve_stdio(stdin, stdout):
    version = None
    for line in stdin:
        message_id = None
        notification = False
        try:
            message = json.loads(line)
            method = message["method"]
            notification = "id" not in message
            message_id = message.get("id")
            params = message.get("params", {})
            headers = {**auth_headers(), "Content-Type": "application/json", "Mcp-Method": method}
            if version:
                headers["MCP-Protocol-Version"] = version
            if method == "tools/call":
                headers["Mcp-Name"] = params["name"]
            reply = request("POST", "/mcp", headers, line.encode())
            if method == "initialize" and reply and "result" in reply:
                version = reply["result"]["protocolVersion"]
            if not notification and reply is None:
                raise ValueError("The Notebook MCP server returned an empty response.")
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException, subprocess.CalledProcessError) as error:
            reply = {"jsonrpc": "2.0", "id": message_id, "error": {"code": -32000, "message": str(error)}}
        if not notification:
            print(json.dumps(reply), file=stdout, flush=True)


def check_connection(headers):
    request("GET", "/v1/notebooks?pageSize=1", headers)
    version = "2026-07-28"
    params = {"_meta": {"io.modelcontextprotocol/protocolVersion": version}}
    data = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": params}
    result = request("POST", "/mcp", {
        **headers, "Content-Type": "application/json",
        "MCP-Protocol-Version": version, "Mcp-Method": "tools/list",
    }, json.dumps(data).encode())
    if "error" in result:
        raise ValueError(f"MCP tools/list: {result['error']}")
    for tool in result["result"]["tools"]:
        print(tool["name"])


def upload(parent, file, headers):
    if not re.fullmatch(r"notebooks/[\w-]+", parent, re.ASCII):
        raise ValueError("Expected notebooks/<notebook-id>.")
    mime, _ = mimetypes.guess_type(file.name)
    if not mime or not file.is_file():
        raise ValueError("Choose a regular file with a recognized MIME type.")
    query = urlencode({"uploadType": "media", "source.displayName": file.name})
    with file.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        if size > 200 * 1024**2:
            raise ValueError("The upload limit is 200 MiB per file.")
        result = request("POST", f"/upload/v1/{parent}/sources:upload?{query}", {
            **headers, "Content-Type": mime, "Content-Length": str(size),
        }, stream)
    source = result["source"]
    name = source["name"]
    print(name, flush=True)
    deadline = time.monotonic() + 120
    while source["state"] == "PROCESSING" and time.monotonic() < deadline:
        time.sleep(3)
        source = request("GET", f"/v1/{name}", headers)
    if source["state"] != "ACTIVE":
        raise ValueError(f"{name}: {source['state']}. Inspect with get_source before uploading again.")
    print("ACTIVE")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="Check notebook access and list the official MCP tools.")
    commands.add_parser("stdio", help="Connect a local MCP client to the official HTTP server.")
    send = commands.add_parser("upload", help="Upload one local file and wait for ingestion.")
    send.add_argument("notebook", metavar="notebooks/ID")
    send.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.action == "stdio":
        serve_stdio(sys.stdin, sys.stdout)
    elif args.action == "check":
        check_connection(auth_headers())
    else:
        upload(args.notebook, args.file, auth_headers())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, http.client.HTTPException, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
