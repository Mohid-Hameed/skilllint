from __future__ import annotations

import errno
import os
import posixpath
import stat
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

from skilllint.findings import Severity
from skilllint.refs import Ref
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


def _escapes_folder(normalized: str) -> bool:
    return normalized.startswith("/") or normalized.split("/", 1)[0] == ".."


def _in_folder_refs(skill: Skill) -> Iterator[tuple[Ref, str]]:
    """Yield each reference that stays inside the skill folder with its normalized path."""
    # A file named twice on one line is one problem, not one per mention. Links go first so
    # the kept mention is the one SL101 always checks, even when a code span of the same
    # path would have been skipped as an example.
    seen: set[tuple[str, int]] = set()
    for ref in sorted(skill.refs, key=lambda candidate: candidate.kind != "link"):
        normalized = posixpath.normpath(ref.path)
        key = (normalized, ref.line)
        if _escapes_folder(normalized) or key in seen:
            continue
        seen.add(key)
        yield ref, normalized


@rule(
    "SL101",
    "missing-file",
    Severity.ERROR,
    "A file referenced from SKILL.md does not exist",
    "The agent follows the path in the instructions; if the file is missing, the command "
    "or read fails at run time.",
    "Add the file at that path, correct the path, or remove the reference.",
)
def check_referenced_file_exists(skill: Skill) -> Iterator[Problem]:
    folder = skill.folder
    top_level = {entry.name for entry in folder.iterdir()} | CONVENTIONAL_FOLDERS
    for ref, normalized in _in_folder_refs(skill):
        first_part = normalized.split("/", 1)[0]
        # Code and fenced tokens are often examples (`src/app.py`), so they are only checked
        # when they point into the skill; a link is always meant to be bundled.
        if ref.kind != "link" and first_part not in top_level:
            continue
        if _stat_or_none(folder / normalized) is None:
            yield ref.line, f"referenced file does not exist: {ref.path}"


@rule(
    "SL102",
    "reference-escapes-folder",
    Severity.ERROR,
    "A link target escapes the skill folder",
    "A link that points outside the skill folder breaks when the skill is copied or "
    "installed somewhere else.",
    "Copy the file into the skill folder, for example under references/, and link to that copy.",
)
def check_reference_stays_in_folder(skill: Skill) -> Iterator[Problem]:
    # Only link targets are checked: `/tmp/out.txt` or `../x` in a command is often an
    # example of the user's own files, while a link target is meant to be bundled.
    for ref in skill.refs:
        if ref.kind == "link" and _escapes_folder(posixpath.normpath(ref.path)):
            yield ref.line, f"reference escapes the skill folder: {ref.path}"


@rule(
    "SL103",
    "script-not-runnable",
    Severity.WARNING,
    "A referenced script has no exec bit and no shebang",
    "An agent that runs a .py or .sh script directly gets a permission error when the file "
    "has neither the exec bit nor a shebang line.",
    "Run chmod +x on the script, or add a shebang such as #!/usr/bin/env python3 as its "
    "first line.",
)
def check_script_is_runnable(skill: Skill) -> Iterator[Problem]:
    folder = skill.folder
    for ref, normalized in _in_folder_refs(skill):
        if not normalized.endswith(SCRIPT_SUFFIXES):
            continue
        script = folder / normalized
        status = _stat_or_none(script)
        if status is None or not stat.S_ISREG(status.st_mode) or os.access(script, os.X_OK):
            continue
        with script.open("rb") as stream:
            has_shebang = stream.read(2) == b"#!"
        if not has_shebang:
            yield ref.line, f"script is not executable and has no shebang: {ref.path}"


@rule(
    "SL104",
    "unreferenced-file",
    Severity.INFO,
    "A bundled file is never referenced in SKILL.md",
    "The agent learns about bundled files from SKILL.md, so a file in scripts/, "
    "references/ or assets/ that it never mentions goes unused.",
    "Mention the file in SKILL.md where the agent should use it, or delete it.",
)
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
