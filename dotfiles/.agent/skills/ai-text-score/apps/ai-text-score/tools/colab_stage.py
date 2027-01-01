"""Run one pipeline stage on a Colab VM: create, upload, run, download, and always stop the VM.

Example:
  uv run python tools/colab_stage.py --name gen --gpu L4 --timeout 14400 \
      --upload training/generate.py:/content/generate.py \
      --download /content/out/edits.parquet:~/.cache/ai-text-score/train/edits.parquet \
      --download '/content/out/edits.parts:~/.cache/ai-text-score/train/edits.parts' \
      --pip vllm -- /content/generate.py --model Qwen/Qwen3-8B

A --download REMOTE may also be a directory or a glob (`/content/out/*.parquet`): the VM packs the matches into one
tar.gz, that file is downloaded and extracted into the LOCAL directory. Downloads retry 3 times. When the remote
script fails or times out, the listed files that exist are still downloaded (partial parts survive), and the VM is
stopped in every case.
"""

from __future__ import annotations

import argparse
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

COLAB = ["colab", "--auth=oauth2"]


def colab(*args: str) -> None:
    print("+", shlex.join([*COLAB, *args]), file=sys.stderr, flush=True)
    subprocess.run([*COLAB, *args], check=True)


LOG = "/content/_stage.log"
RC_FILE = "/content/_stage.rc"
POLL_S = 30
POLL_HEADER = re.compile(r"__POLL__ (?P<size>\d+) (?P<rc>-|\d+)\n")
MAX_POLL_FAILURES = 10  # consecutive; a transient drop must not abandon a multi-hour job


def _exec(session: str, code: str) -> str:
    """Short kernel call. Long-lived exec connections drop (seen during a vLLM pip install), so none is held open."""
    out = subprocess.run(
        [*COLAB, "exec", "-s", session, "--timeout", "120"], input=code, capture_output=True, text=True, check=True
    )
    return out.stdout


def run_remote(session: str, pip: list[str], argv: list[str], timeout: int) -> int:
    """Start pip + the script detached on the VM, then poll its log and exit code until it finishes.

    The job runs outside the notebook kernel (vLLM forks workers) and outlives any dropped connection.
    `colab exec` reports success even when kernel code raises, so the exit code is read from a file.
    """
    steps = []
    if pip:
        steps.append(shlex.join(["python", "-m", "pip", "install", "-q", *pip]))
    steps.append(shlex.join(["python", "-u", *argv]))
    job = f"({' && '.join(steps)}) > {LOG} 2>&1; echo $? > {RC_FILE}"
    _exec(
        session,
        "import subprocess\n"
        f"subprocess.run(['rm', '-f', {LOG!r}, {RC_FILE!r}])\n"
        # The job must not inherit the kernel's stdout: exec waits for every holder of it to close.
        f"subprocess.Popen(['bash', '-c', {job!r}], start_new_session=True, stdin=subprocess.DEVNULL, "
        "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n",
    )
    poll = (
        "import os\n"
        "def _stage_poll(offset):\n"
        f"    data = open({LOG!r}, 'rb').read() if os.path.exists({LOG!r}) else b''\n"
        f"    rc = open({RC_FILE!r}).read().strip() if os.path.exists({RC_FILE!r}) else ''\n"
        "    print('__POLL__', len(data), rc or '-')\n"
        "    print(data[offset:].decode('utf-8', 'replace'), end='')\n"
    )
    offset, failures, deadline = 0, 0, time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            out = _exec(session, poll + f"_stage_poll({offset})\n")
        except subprocess.CalledProcessError as e:
            failures += 1
            print(f"poll failed ({failures}/{MAX_POLL_FAILURES}): {(e.stderr or '').strip()[-200:]}", file=sys.stderr)
            if failures >= MAX_POLL_FAILURES:
                return 1
            time.sleep(POLL_S)
            continue
        failures = 0
        # The CLI may print notices around the cell output, so the header is found by its marker.
        m = POLL_HEADER.search(out)
        if not m:
            failures += 1
            print(f"unparsable poll output ({failures}/{MAX_POLL_FAILURES}): {out[-200:]!r}", file=sys.stderr)
            if failures >= MAX_POLL_FAILURES:
                return 1
            time.sleep(POLL_S)
            continue
        print(out[m.end() :], end="", flush=True)
        offset = int(m["size"])
        if m["rc"] != "-":
            return int(m["rc"])
        time.sleep(POLL_S)
    print(f"timed out after {timeout}s", file=sys.stderr)
    return 1


def pair(spec: str) -> tuple[str, str]:
    src, sep, dst = spec.rpartition(":")
    if not sep or not src or not dst:
        raise argparse.ArgumentTypeError(f"expected SRC:DST, got {spec!r}")
    return src, dst


DOWNLOAD_TRIES = 3
RETRY_DELAY_S = 5.0
KIND = re.compile(r"__KIND__ (?P<kind>file|dir|glob|none)\n")
GLOB_CHARS = re.compile(r"[*?\[]")


def probe(session: str, src: str) -> str:
    """'file', 'dir', 'glob' (pattern with at least one match) or 'none' for a remote path."""
    out = _exec(
        session,
        "import glob, os\n"
        f"src = {src!r}\n"
        "kind = 'dir' if os.path.isdir(src) else 'file' if os.path.isfile(src) else "
        "'glob' if glob.glob(src) else 'none'\n"
        "print('__KIND__', kind)\n",
    )
    m = KIND.search(out)
    if not m:
        raise RuntimeError(f"unparsable probe output for {src}: {out[-200:]!r}")
    return m["kind"]


def retry(what: str, fn: Callable[[], None]) -> bool:
    for attempt in range(1, DOWNLOAD_TRIES + 1):
        try:
            fn()
            return True
        except (subprocess.CalledProcessError, RuntimeError) as e:
            print(f"{what} failed ({attempt}/{DOWNLOAD_TRIES}): {e}", file=sys.stderr)
            if attempt < DOWNLOAD_TRIES:
                time.sleep(RETRY_DELAY_S)
    return False


def download_one(session: str, src: str, dst: str, index: int) -> str:
    """'ok', 'missing' (nothing at the remote path) or 'failed'."""
    local = Path(dst).expanduser()
    try:
        kind = probe(session, src)
    except (subprocess.CalledProcessError, RuntimeError) as e:
        print(f"probe of {src} failed: {e}", file=sys.stderr)
        return "failed"
    if kind == "none":
        print(f"{src}: nothing there", file=sys.stderr)
        return "missing"
    if kind == "file":
        local.parent.mkdir(parents=True, exist_ok=True)
        return "ok" if retry(f"download {src}", lambda: colab("download", "-s", session, src, str(local))) else "failed"
    remote_tar = f"/content/_dl_{index}.tar.gz"
    base = src if kind == "dir" else src.rsplit("/", 1)[0]
    pack = (
        "import glob, os, tarfile\n"
        f"src, base = {src!r}, {base!r}\n"
        "paths = [src] if os.path.isdir(src) else sorted(glob.glob(src))\n"
        f"with tarfile.open({remote_tar!r}, 'w:gz') as t:\n"
        "    for p in paths:\n"
        "        if os.path.isdir(p):\n"
        "            for n in sorted(os.listdir(p)):\n"
        "                t.add(os.path.join(p, n), arcname=n)\n"
        "        else:\n"
        "            t.add(p, arcname=os.path.relpath(p, base))\n"
        "print('packed')\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        tar_local = Path(tmp) / "parts.tar.gz"

        def fetch() -> None:
            _exec(session, pack)
            colab("download", "-s", session, remote_tar, str(tar_local))

        if not retry(f"download {src}", fetch):
            return "failed"
        local.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tar_local) as t:
            t.extractall(local, filter="data")
    return "ok"


def download_all(session: str, specs: list[tuple[str, str]], script_ok: bool) -> bool:
    """Try every listed download. Missing files only count as failures when the script itself succeeded."""
    ok = True
    for i, (src, dst) in enumerate(specs):
        result = download_one(session, src, dst, i)
        if result == "failed" or (result == "missing" and script_ok):
            ok = False
    return ok


NEW_RETRY_S = 60


def create_session(name: str, gpu: str | None, retries: int) -> None:
    """GPU pools answer 503 when momentarily full; keep asking instead of failing a queued run."""
    for attempt in range(retries + 1):
        try:
            colab("new", "-s", name, *(["--gpu", gpu] if gpu else []))
            return
        except subprocess.CalledProcessError:
            if attempt == retries:
                raise
            print(f"session create failed ({attempt + 1}/{retries + 1}); retrying in {NEW_RETRY_S}s", file=sys.stderr)
            time.sleep(NEW_RETRY_S)


def upload_dir(session: str, src: Path, dst: str, index: int) -> None:
    if not src.is_dir():
        raise SystemExit(f"--upload-dir: {src} is not a directory")
    remote_tar = f"/content/_ul_{index}.tar.gz"
    with tempfile.TemporaryDirectory() as tmp:
        local_tar = Path(tmp) / "dir.tar.gz"
        with tarfile.open(local_tar, "w:gz") as t:
            t.add(src, arcname=".")
        colab("upload", "-s", session, str(local_tar), remote_tar)
    _exec(
        session,
        "import os, tarfile\n"
        f"os.makedirs({dst!r}, exist_ok=True)\n"
        f"tarfile.open({remote_tar!r}).extractall({dst!r}, filter='data')\n"
        f"os.remove({remote_tar!r})\n",
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="session name (-s)")
    ap.add_argument("--gpu", help="T4, L4, A100, H100; omit for CPU")
    ap.add_argument("--new-retries", type=int, default=30, help="retries when the GPU pool is full (1/min)")
    ap.add_argument("--timeout", type=int, required=True, help="seconds for pip install + the script run")
    ap.add_argument("--upload", type=pair, action="append", default=[], metavar="LOCAL:REMOTE")
    ap.add_argument(
        "--upload-dir",
        type=pair,
        action="append",
        default=[],
        metavar="LOCAL_DIR:REMOTE_DIR",
        help="directory sent as one tar and extracted on the VM (e.g. finished .parts/ to resume generation)",
    )
    ap.add_argument("--download", type=pair, action="append", default=[], metavar="REMOTE:LOCAL")
    ap.add_argument("--pip", action="append", default=[], help="package to pip install on the VM")
    ap.add_argument(
        "--hf-token-file",
        type=Path,
        help="token copied to the VM's HF cache; the VM is destroyed at the end, so the copy goes with it",
    )
    ap.add_argument("script", help="remote path of the script to run (upload it first)")
    ap.add_argument("script_args", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)

    rc, downloads_ok, stop_ok = 1, True, True
    try:
        create_session(a.name, a.gpu, a.new_retries)
        # `colab upload` cannot create directories, so nested targets are moved into place on the VM.
        if a.hf_token_file:
            colab("upload", "-s", a.name, str(a.hf_token_file.expanduser()), "/content/_hf_token")
            _exec(
                a.name,
                "import os, shutil\n"
                "os.makedirs('/root/.cache/huggingface', exist_ok=True)\n"
                "shutil.move('/content/_hf_token', '/root/.cache/huggingface/token')\n",
            )
        for src, dst in a.upload:
            colab("upload", "-s", a.name, str(Path(src).expanduser()), dst)
        for i, (src, dst) in enumerate(a.upload_dir):
            upload_dir(a.name, Path(src).expanduser(), dst, i)
        args = a.script_args[1:] if a.script_args[:1] == ["--"] else a.script_args
        print("+ exec", a.script, shlex.join(args), file=sys.stderr, flush=True)
        rc = run_remote(a.name, a.pip, [a.script, *args], a.timeout)
        if rc != 0:
            print(f"remote script exited with {rc}; downloading what exists", file=sys.stderr)
        downloads_ok = download_all(a.name, a.download, rc == 0)
    finally:
        try:
            colab("stop", "-s", a.name)
        except subprocess.CalledProcessError as e:
            stop_ok = False
            print(f"COLAB STOP FAILED ({e}); the VM may still be running and billing: stop it by hand", file=sys.stderr)
    if rc != 0:
        return rc
    return 0 if downloads_ok and stop_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
