from __future__ import annotations

import errno
import os
import posixpath
import stat
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

from skilllint.findings import Severity
from skilllint.refs import extract_refs
from skilllint.rules import Problem, rule
from skilllint.skill import Skill

CONVENTIONAL_FOLDERS = frozenset({"scripts", "references", "assets", "templates"})
BUNDLED_FOLDERS = ("scripts", "references", "assets")
SCRIPT_SUFFIXES = (".sh", ".py")


def _stat_or_none(path: Path) -> os.stat_result | None:
    """Stat a path; only "no such file" style errors count as missing, others propagate."""
    try:
        return os.stat(path)
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return None
    except OSError as error:
        # A path component over the filesystem limit, or a symlink loop, can never name a file.
        if error.errno in (errno.ENAMETOOLONG, errno.ELOOP):
            return None
        raise


@rule("SL101", Severity.ERROR)
def check_referenced_file_exists(skill: Skill) -> Iterator[Problem]:
    folder = skill.folder
    top_level = {entry.name for entry in folder.iterdir()} | CONVENTIONAL_FOLDERS
    for ref in extract_refs(skill):
        normalized = posixpath.normpath(ref.path)
        first_part = normalized.split("/", 1)[0]
        if normalized.startswith("/") or first_part == "..":
            continue
        # Code and fenced tokens are often examples (`src/app.py`), so they are only checked
        # when they point into the skill; a link is always meant to be bundled.
        if ref.kind != "link" and first_part not in top_level:
            continue
        if _stat_or_none(folder / normalized) is None:
            yield ref.line, f"referenced file does not exist: {ref.path}"


@rule("SL102", Severity.ERROR)
def check_reference_stays_in_folder(skill: Skill) -> Iterator[Problem]:
    # Only link targets are checked: `/tmp/out.txt` or `../x` in a command is often an
    # example of the user's own files, while a link target is meant to be bundled.
    for ref in extract_refs(skill):
        if ref.kind != "link":
            continue
        normalized = posixpath.normpath(ref.path)
        if normalized.startswith("/") or normalized.split("/", 1)[0] == "..":
            yield ref.line, f"reference escapes the skill folder: {ref.path}"


@rule("SL103", Severity.WARNING)
def check_script_is_runnable(skill: Skill) -> Iterator[Problem]:
    folder = skill.folder
    for ref in extract_refs(skill):
        normalized = posixpath.normpath(ref.path)
        if (
            not normalized.endswith(SCRIPT_SUFFIXES)
            or normalized.startswith("/")
            or normalized.split("/", 1)[0] == ".."
        ):
            continue
        script = folder / normalized
        status = _stat_or_none(script)
        if status is None or not stat.S_ISREG(status.st_mode) or os.access(script, os.X_OK):
            continue
        with script.open("rb") as stream:
            has_shebang = stream.read(2) == b"#!"
        if not has_shebang:
            yield ref.line, f"script is not executable and has no shebang: {ref.path}"


@rule("SL104", Severity.INFO)
def check_bundled_file_is_referenced(skill: Skill) -> Iterator[Problem]:
    # The finding is about the folder rather than a line of SKILL.md, so it points at line 1.
    folder = skill.folder
    for top in BUNDLED_FOLDERS:
        for path in sorted((folder / top).rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(folder).as_posix()
            if relative not in skill.text and quote(relative) not in skill.text:
                yield 1, f"bundled file is never referenced: {relative}"
