from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from gemini_task_docs import DocsWorkspace, OutsideDocsScope


class TestDocsWorkspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.project = self.base / "my project"
        self.dotfiles = self.base / "dotfiles"
        (self.project / "docs/nested").mkdir(parents=True)
        self.skill = self.dotfiles / "dotfiles/.agent/skills/writing/SKILL.md"
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text("skill")
        self.workspace = DocsWorkspace(self.project, self.dotfiles)

    def test_read_scope_and_config(self):
        (self.project / "module.py").write_text("one\ntwo\nthree\n")
        self.assertEqual(self.workspace.run("read_file", {"path": "module.py", "offset": -2, "length": 1}),
                         "[Partial read: offsets [1, 2) of 3 lines.]\ntwo\n")
        self.assertIn("skill", self.workspace.run("read_multiple_files", {"paths": [str(self.skill), "module.py"]}))
        self.assertIn("[DIR] docs", self.workspace.run("list_directory", {"path": "."}))
        self.assertIn(str(self.project), self.workspace.run("get_config", {}))

    def test_long_read_identifies_remaining_lines(self):
        (self.project / "README.md").write_text("line\n" * 1000 + "last\n")
        first = self.workspace.run("read_file", {"path": "README.md", "origin": "llm"})
        self.assertTrue(first.startswith("[Partial read: offsets [0, 1000) of 1001 lines.]"))
        self.assertNotIn("last", first)
        tail = self.workspace.run("read_file", {"path": "README.md", "offset": 1000})
        self.assertTrue(tail.endswith("last\n"))

    def test_write_scope_and_exact_edit(self):
        run = self.workspace.run
        for path in ("README.md", "README_JA.md", "docs/nested/guide.md"):
            with self.subTest(path=path):
                run("write_file", {"path": path, "content": "first"})
                with self.assertRaises(ValueError):
                    run("write_file", {"path": path, "content": "overwrite"})
                run("write_file", {"path": path, "mode": "append", "content": " line"})
                run("edit_block", {"file_path": path, "old_string": "first", "new_string": "next"})
                with self.assertRaises(ValueError):
                    run("edit_block", {"file_path": path, "old_string": "absent", "new_string": "wrong"})
                self.assertEqual((self.project / path).read_text(), "next line")

    def test_concurrent_appends_are_preserved(self):
        def append(index):
            self.workspace.run("write_file", {"path": "README.md", "mode": "append", "content": f"{index}\n"})

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(append, range(32)))
        self.assertCountEqual((self.project / "README.md").read_text().splitlines(), map(str, range(32)))

    def test_reads_and_writes_from_parent_workspace(self):
        repo = self.project / "jabara"
        (repo / ".git").mkdir(parents=True)
        (repo / "docs").mkdir()
        (repo / ".agent/skills/example").mkdir(parents=True)
        (repo / ".agent/skills/example/SKILL.md").write_text("child skill")
        for path in ("jabara/README_JA.md", "jabara/docs/usage.md"):
            self.workspace.run("write_file", {"path": path, "content": "ok"})
            self.assertEqual((self.project / path).read_text(), "ok")
        self.assertEqual(self.workspace.run("read_file", {"path": "jabara/.agent/skills/example/SKILL.md"}), "child skill")
        with self.assertRaises(OutsideDocsScope):
            self.workspace.run("write_file", {"path": "unrelated/README.md", "content": "no"})

    def test_other_requests_outside_scope(self):
        for tool, args in [
            ("start_process", {"command": "pwd"}), ("set_config_value", {}),
            ("read_file", {"path": "README.md", "isUrl": True}),
            ("read_file", {"path": "../unrelated"}), ("read_file", {"path": ".git/config"}),
            ("write_file", {"path": "docs/example.py", "content": ""}),
            ("write_file", {"path": "src/example.md", "content": ""}),
            ("write_file", {"path": str(self.skill), "content": ""}),
            ("read_multiple_files", {"paths": [str(self.skill), str(self.base / "unrelated")]}),
        ]:
            with self.subTest(tool=tool, args=args), self.assertRaises(OutsideDocsScope):
                self.workspace.run(tool, args)

    def test_link_targets_are_not_read_or_modified(self):
        other = self.base / "outside"
        other.mkdir()
        target = other / "outside.md"
        target.write_text("outside")
        (self.project / "docs/link").symlink_to(other, target_is_directory=True)
        os.link(target, self.project / "docs/hard.md")
        for path in ("docs/link/outside.md", "docs/hard.md"):
            for tool,args in (("read_file", {"path": path}),
                              ("write_file", {"path": path, "mode": "rewrite", "content": "changed"})):
                with self.subTest(path=path, tool=tool), self.assertRaises(OutsideDocsScope):
                    self.workspace.run(tool, args)
        self.assertNotIn("outside.md", self.workspace.run("list_directory", {"path": "docs", "depth": 3}))
        self.assertEqual(target.read_text(), "outside")


if __name__ == "__main__":
    unittest.main()
