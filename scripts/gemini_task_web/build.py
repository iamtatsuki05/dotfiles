"""Build only the pinned Gemini Web client, without an HTTP server or account importer."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
MODULE = "github.com/Mag1cFall/Gemini-Web2API@v0.2.4"
CHECKSUM = "h1:FUoq0pE24D22ObUeEIuh+of4XyPCvVqoJ8/h1b+FYOU="
PATCH = HERE / "no-consent.patch"


def build(target, *, test=False):
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        root = Path(tmp)
        env = dict(os.environ, GOENV="off", GOWORK="off", GOTOOLCHAIN="go1.27.4", GOFLAGS="",
                   GOSUMDB="sum.golang.org", GOPROXY="https://proxy.golang.org")

        def go(*args):
            return subprocess.run(["go", *args], cwd=root, env=env, check=True,
                                  stdout=subprocess.PIPE if args[0] == "mod" else sys.stderr)

        module = json.loads(go("mod", "download", "-json", MODULE).stdout)
        if module["Sum"] != CHECKSUM:
            raise ValueError("Gemini-Web2API source checksum mismatch")
        src = Path(module["Dir"])
        for name in ("go.mod", "go.sum", "LICENSE"):
            shutil.copyfile(src / name, root / name)
        for package in ("auth", "gemini", "logging"):
            dest = root / "internal" / package
            dest.mkdir(parents=True)
            for file in (src / "internal" / package).glob("*.go"):
                if not file.name.endswith("_test.go"):
                    shutil.copyfile(file, dest / file.name)
        # The upstream CLI can accept Google terms on first use. Only build the fail-closed variant.
        subprocess.run(["/usr/bin/patch", "-s", "-F", "0", "client.go", str(PATCH)],
                       cwd=root / "internal/gemini", check=True, stdout=sys.stderr)
        cmd = root / "cmd/gemini-task"
        cmd.mkdir(parents=True)
        shutil.copyfile(HERE / "client.go", cmd / "client.go")
        if test:
            shutil.copyfile(HERE / "client_test.go", cmd / "client_test.go")
            go("vet", "-mod=readonly", "./...")
            go("test", "-mod=readonly", "-race", "./...")
        go("build", "-trimpath", "-mod=readonly", "-o", "client", "./cmd/gemini-task")
        if not test:
            (root / "LICENSE").replace(target.parent / "Gemini-Web2API.LICENSE")
            (root / "client").replace(target)


def binary():
    cache = Path.home() / "Library/Caches/gemini-task"
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    digest = hashlib.sha256()
    for path in (Path(__file__), HERE / "client.go", PATCH):
        digest.update(path.read_bytes())
    target = cache / ("web-" + digest.hexdigest()[:16])
    if not target.exists():
        build(target)
    return target


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        with tempfile.TemporaryDirectory() as tmp:
            build(Path(tmp) / "client", test=True)
    else:
        print(binary())
