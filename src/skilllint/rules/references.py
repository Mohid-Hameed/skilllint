from __future__ import annotations

import posixpath
from collections.abc import Iterator

from skilllint.findings import Severity
from skilllint.refs import extract_refs
from skilllint.rules import Problem, rule
from skilllint.skill import Skill

CONVENTIONAL_FOLDERS = frozenset({"scripts", "references", "assets", "templates"})


@rule("SL101", Severity.ERROR)
def check_referenced_file_exists(skill: Skill) -> Iterator[Problem]:
    folder = skill.folder
    top_level = {entry.name for entry in folder.iterdir()} | CONVENTIONAL_FOLDERS
    for ref in extract_refs(skill):
        normalized = posixpath.normpath(ref.path)
        first_part = normalized.split("/", 1)[0]
        if normalized.startswith("/") or first_part == ".." or first_part not in top_level:
            continue
        if not (folder / normalized).exists():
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
