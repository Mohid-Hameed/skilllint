from __future__ import annotations

import enum
import os
from dataclasses import dataclass
from pathlib import Path


class Severity(enum.Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: Severity
    path: Path
    line: int
    message: str

    @property
    def sort_key(self) -> tuple[str, int, str]:
        return (str(self.path), self.line, self.rule_id)


def display_path(path: Path) -> Path:
    """The path as printed: relative to the working directory when it lies inside it."""
    try:
        return Path(os.path.abspath(path)).relative_to(Path.cwd())
    except ValueError:
        return path
