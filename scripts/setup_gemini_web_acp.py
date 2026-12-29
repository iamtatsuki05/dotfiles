"""Install the isolated Gemini Web ACP provider for T3 Code on Apple Silicon."""

from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import tempfile

from agent_account_settings import stage_file, update_t3


VERSION = "0.5.5"
CONTENT_SHA256 = "ecc7bc5a65b541e8c9c0ce14d1a5a5fd58123ad94f2db9de04d4f2c1ab37920e"
BRIDGE_SHA256 = "eb78b21e8df7ed3643edb7ebf5f3e33561b55527675fe6e17151924a5effe3fd"
CHROME = "159.0.8154.112"
CHROME_SHA256 = "5e17989f49537c43cc79c976d395f59fdae24d3e5c819922fd7ead662d9ad743"
BROWSER = "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
PROVIDER = "gemini-web-acp"


def download(url, target, digest):
    subprocess.run(["/usr/bin/curl", "-q", "-fsSL", "--proto", "=https", "--retry", "2",
                    "-o", str(target), url], check=True)
    with target.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"SHA-256 mismatch for {target.name}")


def patch_extension(extension):
    patch = Path(__file__).resolve().with_name("gemini_web_acp.patch")
    subprocess.run(["/usr/bin/patch", "-s", "-f", "-F", "0", "content.js", patch],
                   cwd=extension, check=True)


def install(root):
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp)
        archive = stage / "bridge.tar.gz"
        download(f"https://github.com/Ch4nch1/gemini-web-acp/releases/download/v{VERSION}/"
                 f"gemini-web-acp-v{VERSION}.tar.gz", archive, BRIDGE_SHA256)
        subprocess.run(["/usr/bin/tar", "-xzf", archive, "-C", stage], check=True)
        package = stage / f"gemini-web-acp-v{VERSION}"
        package.chmod(0o700)
        patch_extension(package / "extension")
        chrome = stage / "chrome.zip"
        download(f"https://storage.googleapis.com/chrome-for-testing-public/{CHROME}/mac-arm64/"
                 "chrome-mac-arm64.zip", chrome, CHROME_SHA256)
        subprocess.run(["/usr/bin/ditto", "-x", "-k", chrome, package], check=True)
        if not os.access(package / BROWSER, os.X_OK):
            raise ValueError("Missing Chrome for Testing executable")
        (package / ".dotfiles-version").write_text(f"{VERSION} {CHROME}\n")
        package.rename(root)


def register(instances, launcher):
    entry = {
        "driver": "acpRegistry", "displayName": "Gemini Task", "enabled": True,
        "config": {"source": "local", "commandPath": str(launcher), "commandArgs": ["acp"]},
    }
    current = instances.setdefault(PROVIDER, entry)
    if current["driver"] != entry["driver"] or any(
        current["config"].get(k) != v for k, v in entry["config"].items()
    ):
        raise ValueError("Conflicting T3 Gemini Web ACP provider")


def node_executable():
    node = shutil.which("node")
    if not node or int(subprocess.check_output([node, "-p", "process.versions.node.split('.')[0]"])) < 24:
        raise SystemExit("Node.js 24 or newer is required")
    return subprocess.check_output([node, "-p", "process.execPath"], text=True).strip()


def main():
    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        raise SystemExit("Requires Apple Silicon macOS")
    os.umask(0o077)
    home = Path.home()
    settings = home / ".t3/userdata/settings.json"
    if not settings.is_file():
        raise SystemExit("Start T3 Code once before setup")
    node = node_executable()
    root = home / ".local/share/gemini-web-acp"
    launcher = home / ".local/bin/gemini-web-acp"
    target = root / "launcher"
    if os.path.lexists(launcher) and (not launcher.is_symlink() or launcher.readlink() != target):
        raise SystemExit(f"Refusing to replace {launcher}")
    if not root.exists():
        install(root)
    if root.is_symlink() or (root / ".dotfiles-version").read_text() != f"{VERSION} {CHROME}\n":
        raise SystemExit(f"Unexpected installation at {root}")
    if hashlib.sha256((root / "extension/content.js").read_bytes()).hexdigest() != CONTENT_SHA256:
        raise SystemExit(f"Unexpected Gemini extension at {root}. Check the installed patch before continuing.")
    script = f"""#!/bin/bash
set -eu
umask 077
for key in "${{!GEMINI_WEB_ACP_@}}"; do unset "$key"; done
export GEMINI_WEB_ACP_BROWSER_BIN={shlex.quote(str(root / BROWSER))}
test -x "$GEMINI_WEB_ACP_BROWSER_BIN" || exit 1
export GEMINI_WEB_ACP_TOOL_TRANSPORT=loopback
export GEMINI_WEB_ACP_NATIVE_MCP=0
export GEMINI_WEB_ACP_AUTO_BOOTSTRAP=0
exec {shlex.join([node, "--no-warnings", str(root / "src/cli.mjs")])} "$@"
"""
    with ExitStack() as stack, ExitStack() as rollback:
        staged = stage_file(stack, target, script.encode())
        staged.chmod(0o700)
        staged.replace(target)
        launcher.parent.mkdir(parents=True, exist_ok=True)
        if not launcher.is_symlink():
            launcher.symlink_to(target)
        subprocess.run([launcher, "setup", "--no-pin-node"], check=True, stdout=subprocess.DEVNULL)
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        (directory / "t3-settings.json").symlink_to(settings)
        update_t3(stack, rollback, directory, lambda entries: register(entries, launcher))
        rollback.pop_all()
    print("Gemini Task registered. Run gemini-web-acp launch-browser --show to sign in.")


if __name__ == "__main__":
    main()
