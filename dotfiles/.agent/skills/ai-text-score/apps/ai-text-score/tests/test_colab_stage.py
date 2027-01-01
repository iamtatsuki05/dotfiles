import io
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import colab_stage as cs


class FakeVM:
    """Records colab CLI calls; `files` maps remote path -> bytes, `fail_downloads` counts forced download errors."""

    def __init__(self, files: dict[str, bytes], fail_downloads: int = 0) -> None:
        self.files, self.fail_downloads = files, fail_downloads
        self.calls: list[tuple[str, ...]] = []

    def colab(self, *args: str) -> None:
        self.calls.append(args)
        if args[0] == "download":
            if self.fail_downloads:
                self.fail_downloads -= 1
                raise subprocess.CalledProcessError(1, "colab")
            src, dst = args[3], Path(args[4])
            data = self.files[src] if src in self.files else self.make_tar(src)
            dst.write_bytes(data)

    def make_tar(self, remote_tar: str) -> bytes:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            for name, data in {"part-1.parquet": b"one", "part-2.parquet": b"two"}.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
        return buf.getvalue()

    def exec(self, session: str, code: str) -> str:
        if "__KIND__" in code:
            src = code.split("src = ")[1].split("\n")[0].strip("'")
            kind = (
                "file" if src in self.files else "dir" if src.endswith(".parts") else "glob" if "*" in src else "none"
            )
            return f"__KIND__ {kind}\n"
        return "packed\n"


@pytest.fixture
def vm(monkeypatch: pytest.MonkeyPatch) -> FakeVM:
    v = FakeVM({"/content/out/a.parquet": b"data"})
    monkeypatch.setattr(cs, "colab", v.colab)
    monkeypatch.setattr(cs, "_exec", v.exec)
    monkeypatch.setattr(cs, "RETRY_DELAY_S", 0.0)
    monkeypatch.setattr(cs, "NEW_RETRY_S", 0.0)
    return v


def test_download_retries_three_times(vm: FakeVM, tmp_path: Path) -> None:
    vm.fail_downloads = 2
    assert cs.download_one("s", "/content/out/a.parquet", str(tmp_path / "x" / "a.parquet"), 0) == "ok"
    assert (tmp_path / "x" / "a.parquet").read_bytes() == b"data"
    vm.fail_downloads = 3
    assert cs.download_one("s", "/content/out/a.parquet", str(tmp_path / "b.parquet"), 0) == "failed"


def test_directory_and_glob_arrive_as_one_tar_extracted_locally(vm: FakeVM, tmp_path: Path) -> None:
    assert cs.download_one("s", "/content/out/gen.parts", str(tmp_path / "parts"), 0) == "ok"
    assert (tmp_path / "parts" / "part-2.parquet").read_bytes() == b"two"
    assert cs.download_one("s", "/content/out/part-*.parquet", str(tmp_path / "globbed"), 1) == "ok"
    assert (tmp_path / "globbed" / "part-1.parquet").read_bytes() == b"one"
    assert sum(c[0] == "download" for c in vm.calls) == 2  # one tar each, not one call per file


def test_missing_remote_is_not_fatal_after_a_failed_script(vm: FakeVM, tmp_path: Path) -> None:
    specs = [("/content/out/nope.parquet", str(tmp_path / "n")), ("/content/out/a.parquet", str(tmp_path / "a"))]
    assert cs.download_all("s", specs, script_ok=False) is True
    assert (tmp_path / "a").exists() and not (tmp_path / "n").exists()
    assert cs.download_all("s", specs, script_ok=True) is False


def run_main(monkeypatch: pytest.MonkeyPatch, vm: FakeVM, tmp_path: Path, rc: int, new_fails: bool = False) -> int:
    def colab(*args: str) -> None:
        if args[0] == "new" and new_fails:
            vm.calls.append(args)
            raise subprocess.CalledProcessError(1, "colab")
        vm.colab(*args)

    monkeypatch.setattr(cs, "colab", colab)
    monkeypatch.setattr(cs, "run_remote", lambda *a, **k: rc)
    argv = ["--name", "n", "--timeout", "5", "--download", f"/content/out/a.parquet:{tmp_path / 'a'}", "/content/g.py"]
    return cs.main(argv)


def test_failed_script_still_downloads_and_always_stops(
    vm: FakeVM, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert run_main(monkeypatch, vm, tmp_path, rc=3) == 3
    assert (tmp_path / "a").read_bytes() == b"data"
    assert vm.calls[0][0] == "new" and vm.calls[-1][0] == "stop"


def test_stop_runs_even_when_new_fails(vm: FakeVM, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    with pytest.raises(subprocess.CalledProcessError):
        run_main(monkeypatch, vm, tmp_path, rc=0, new_fails=True)
    assert [c[0] for c in vm.calls] == ["new"] * 31 + ["stop"]  # default 30 retries, then stop


def test_successful_run_with_failed_download_is_reported(
    vm: FakeVM, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    vm.fail_downloads = 3
    assert run_main(monkeypatch, vm, tmp_path, rc=0) == 2
    assert vm.calls[-1][0] == "stop"
