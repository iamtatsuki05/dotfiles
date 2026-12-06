"""File operations pre-approved for a single gemini-task documentation session."""

from contextlib import contextmanager
from pathlib import Path
import errno
import os
import secrets
import stat
import threading

MAX_BYTES = 4 * 1024 * 1024
MAX_ENTRIES = 1000


class OutsideDocsScope(Exception):
    """This operation is unavailable in the prompt-free document session."""


@contextmanager
def directory_fd(path):
    # Pin each ancestor so a symlink replacement cannot redirect an approved operation.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def text_file(parent, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
            raise OutsideDocsScope
        data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES or b"\x00" in data:
            raise OutsideDocsScope
        return data.decode("utf-8"), stat.S_IMODE(info.st_mode)


def listing(path, depth):
    lines = []

    def visit(parent, prefix, remaining):
        with os.scandir(parent) as entries:
            for entry in entries:
                if len(lines) >= MAX_ENTRIES:
                    return
                if entry.name.startswith("."):
                    continue
                name = prefix + entry.name
                is_dir = entry.is_dir(follow_symlinks=False)
                kind = "DIR" if is_dir else "LINK" if entry.is_symlink() else "FILE"
                lines.append(f"[{kind}] {name}")
                if is_dir and remaining > 1:
                    fd = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                    try:
                        visit(fd, name + "/", remaining - 1)
                    finally:
                        os.close(fd)

    if type(depth) is not int or not 1 <= depth <= 8:
        raise OutsideDocsScope
    with directory_fd(path) as fd:
        visit(fd, "", depth)
    if len(lines) == MAX_ENTRIES:
        lines.append("[Listing limit reached; request a subdirectory.]")
    return "\n".join(lines)


class DocsWorkspace:
    def __init__(self, project, dotfiles):
        self.project = project
        self._write_lock = threading.Lock()
        pstack = dotfiles / "dotfiles/.agent/apps/pstack/canonical"
        self.read_roots = (
            project / ".agent/skills", project,
            dotfiles / "dotfiles/.agent/skills", pstack / "skills", pstack / "agents",
        )
        self.policy_readme = pstack / "README.md"

    def repository_path(self, rel):
        if len(rel.parts) > 1 and (self.project / rel.parts[0] / ".git").exists():
            return Path(*rel.parts[1:])
        return rel

    def path(self, value, *, write=False):
        if not isinstance(value, str) or not value or "://" in value or value.startswith("~"):
            raise OutsideDocsScope
        path = Path(os.path.normpath(self.project / value))
        if write:
            rel = path.relative_to(self.project) if path.is_relative_to(self.project) else None
            if rel is None or not rel.parts or any(part.startswith(".") for part in rel.parts):
                raise OutsideDocsScope
            rel = self.repository_path(rel)
            if rel.suffix.lower() != ".md":
                raise OutsideDocsScope
            if (len(rel.parts) == 1 and (rel.stem == "README" or rel.stem.startswith("README_"))
                    or len(rel.parts) > 1 and rel.parts[0] == "docs"):
                return path
        else:
            if path.is_relative_to(self.project):
                rel = self.repository_path(path.relative_to(self.project))
                if rel.parts[:2] == (".agent", "skills") and not any(
                    part.startswith(".") for part in rel.parts[2:]
                ):
                    return path
            if path == self.policy_readme:
                return path
            for root in self.read_roots:
                if path.is_relative_to(root) and not any(p.startswith(".") for p in path.relative_to(root).parts):
                    return path
        raise OutsideDocsScope

    def read(self, value):
        path = self.path(value)
        with directory_fd(path.parent) as fd:
            return text_file(fd, path.name)[0]

    def write(self, name, args):
        path = self.path(args.get("file_path" if name == "edit_block" else "path"), write=True)
        with directory_fd(path.parent) as parent:
            try:
                original, permissions = text_file(parent, path.name)
            except FileNotFoundError:
                if name == "edit_block":
                    raise
                original, permissions = "", 0o600
            if name == "edit_block":
                old, new = args.get("old_string"), args.get("new_string")
                count = args.get("expected_replacements", 1)
                if not isinstance(old, str) or not old or not isinstance(new, str):
                    raise OutsideDocsScope
                if type(count) is not int or count < 1 or original.count(old) != count:
                    raise ValueError("Exact match count differs; read the document again before editing.")
                updated = original.replace(old, new)
            else:
                content = args.get("content")
                if not isinstance(content, str):
                    raise OutsideDocsScope
                if original and "mode" not in args:
                    raise ValueError("Existing document: specify mode 'rewrite' or 'append'.")
                mode = args.get("mode", "rewrite")
                if mode not in ("rewrite", "append"):
                    raise ValueError("Unknown write mode.")
                updated = original + content if mode == "append" else content
            data = updated.encode("utf-8")
            if len(data) > MAX_BYTES or b"\0" in data:
                raise OutsideDocsScope
            tmp = ".gemini-doc-" + secrets.token_hex(12)
            fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=parent)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    os.fchmod(stream.fileno(), permissions & 0o777)
                os.replace(tmp, path.name, src_dir_fd=parent, dst_dir_fd=parent)
            finally:
                try:
                    os.unlink(tmp, dir_fd=parent)
                except FileNotFoundError:
                    pass
        return f"Updated {path}"

    def run(self, name, args):
        accepted = {
            "get_config": set(), "list_directory": {"path", "depth"},
            "read_file": {"path", "offset", "length", "isUrl"}, "read_multiple_files": {"paths"},
            "write_file": {"path", "content", "mode"},
            "edit_block": {"file_path", "old_string", "new_string", "expected_replacements"},
        }
        if args.get("origin") == "llm":
            args = {key: value for key, value in args.items() if key != "origin"}
        if name not in accepted or args.keys() - accepted[name]:
            raise OutsideDocsScope
        try:
            if name == "get_config":
                return (f"gemini-task document session. Working directory: {self.project}. "
                        f"Read text under: {', '.join(map(str, self.read_roots))}; {self.policy_readme}. "
                        "Write README Markdown and docs/**/*.md at the workspace root or in a direct child Git repository. Unsupported operations are refused immediately.")
            if name == "list_directory":
                return listing(self.path(args.get("path")), args.get("depth", 2))
            if name == "read_file":
                if args.get("isUrl", False) is not False:
                    raise OutsideDocsScope
                lines = self.read(args.get("path")).splitlines(keepends=True)
                offset, length = args.get("offset", 0), args.get("length", 1000)
                if type(offset) is not int or type(length) is not int or length < 0:
                    raise OutsideDocsScope
                start = max(0, len(lines) + offset) if offset < 0 else min(offset, len(lines))
                end = min(start + length, len(lines))
                text = "".join(lines[start:end])
                if start == 0 and end == len(lines):
                    return text
                return f"[Partial read: offsets [{start}, {end}) of {len(lines)} lines.]\n{text}"
            if name == "read_multiple_files":
                paths = args.get("paths")
                if not isinstance(paths, list) or not 1 <= len(paths) <= 32:
                    raise OutsideDocsScope
                parts = []
                total = 0
                for value in paths:
                    text = self.read(value)
                    total += len(text.encode("utf-8"))
                    if total > MAX_BYTES:
                        raise OutsideDocsScope
                    parts.append(f"{value}:\n{text}")
                return "\n\n".join(parts)
            with self._write_lock:
                return self.write(name, args)
        except UnicodeDecodeError:
            raise OutsideDocsScope from None
        except OSError as error:
            if error.errno in (errno.ELOOP, errno.ENOTDIR, errno.EISDIR):
                raise OutsideDocsScope from None
            raise
