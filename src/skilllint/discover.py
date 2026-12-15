from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path

SKILL_FILENAME = "SKILL.md"
SKIPPED_DIRECTORIES = frozenset({".git", "node_modules", ".venv"})


def discover_skill_files(paths: Iterable[Path]) -> list[Path]:
    """Return the sorted, de-duplicated SKILL.md files found under `paths`."""
    found: dict[Path, Path] = {}
    for path in paths:
        if path.is_dir():
            candidates = _walk_directory(path)
        elif path.is_file():
            if path.name != SKILL_FILENAME:
                raise ValueError(f"{path} is not a {SKILL_FILENAME} file or a directory")
            candidates = [path]
        else:
            raise FileNotFoundError(f"{path} does not exist")
        for candidate in candidates:
            # Overlapping arguments (a folder and its SKILL.md) must yield one entry.
            found.setdefault(candidate.resolve(), candidate)
    return sorted(found.values())


def _raise(error: OSError) -> None:
    raise error


def _walk_directory(root: Path) -> list[Path]:
    skill_files = []
    # os.walk ignores unreadable directories by default, which would report 0 skills.
    for directory, subdirectories, filenames in os.walk(root, onerror=_raise):
        subdirectories[:] = [name for name in subdirectories if name not in SKIPPED_DIRECTORIES]
        if SKILL_FILENAME in filenames:
            skill_files.append(Path(directory) / SKILL_FILENAME)
    return skill_files
