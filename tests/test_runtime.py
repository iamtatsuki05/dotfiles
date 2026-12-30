import os
import subprocess
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "scripts/lib"
SHELLS = (("/bin/bash", "--noprofile"), ("/bin/zsh", "-f"))


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)

    def run_shell(self, shell, program, *args):
        return subprocess.run(
            [*shell, "-c", program, "_", LIB, *args],
            cwd=self.root,
            env={"PATH": "/usr/bin:/bin", "HOME": str(self.root)},
            capture_output=True, text=True, timeout=3, check=True,
        ).stdout.strip()

    def test_search_skips_empty_entries_and_directories(self):
        (self.root / "pipe").mkdir()
        for name in ("brew", "probe"):
            for directory in (self.root, self.root / "valid"):
                directory.mkdir(exist_ok=True)
                (directory / name).touch(mode=0o700)
            (self.root / "first" / name).mkdir(parents=True)
            os.mkfifo(self.root / "pipe" / name, mode=0o700)
        (self.root / "prefix/bin/brew").mkdir(parents=True)
        lookup = """
            source "$1/runtime.sh"
            source "$1/homebrew.sh"
            PATH=$2
            HOMEBREW_PREFIX=prefix
            if dotfiles_resolve_command_from_path probe; then
                echo "probe=$REPLY"
            else
                echo "probe unavailable"
            fi
            dotfiles_find_homebrew || echo "brew unavailable"
        """
        for shell in SHELLS:
            for path in ("", ":", "::", "missing::"):
                with self.subTest(shell=shell[0], path=path):
                    selected = self.run_shell(shell, lookup, path)
                    probe, brew = selected.splitlines()
                    self.assertEqual(probe, "probe unavailable")
                    self.assertIn(brew, ("brew unavailable", "/opt/homebrew/bin/brew", "/usr/local/bin/brew"))
            for path, expected in ((":first::valid::", "valid"), ("pipe:valid", "valid"), (".", ".")):
                with self.subTest(shell=shell[0], path=path):
                    selected = self.run_shell(shell, lookup, path)
                    self.assertEqual(selected.splitlines(), [f"probe={expected}/probe", f"{expected}/brew"])

    def test_homebrew_prefers_the_explicit_prefix_without_changing_path(self):
        for name in ("prefix/bin", "bin"):
            directory = self.root / name
            directory.mkdir(parents=True)
            (directory / "brew").touch(mode=0o700)
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_shell(shell, """
                    source "$1/runtime.sh"
                    source "$1/homebrew.sh"
                    PATH=bin
                    HOMEBREW_PREFIX=prefix
                    dotfiles_find_homebrew
                    echo "$REPLY"
                    echo "$PATH"
                """)
                self.assertEqual(result.splitlines(), ["prefix/bin/brew", "prefix/bin/brew", "bin"])

    def test_temp_file_is_private_and_does_not_follow_dangling_link(self):
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                created = self.run_shell(shell, """
                    set -e
                    source "$1/runtime.sh"
                    umask 022
                    ln -s missing "file.$$.0"
                    dotfiles_create_unique_temp_file "$PWD" file
                    echo "$REPLY"
                """)
                self.assertFalse((self.root / "missing").exists())
                self.assertTrue(Path(created).is_file())
                self.assertEqual(Path(created).stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
