from __future__ import annotations

import enum
import os
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


class Severity(enum.Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"

    @property
    def rank(self) -> int:
        """Position in definition order: 0 for the most severe."""
        return list(Severity).index(self)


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


@dataclass(frozen=True)
class Summary:
    skills: int
    errors: int
    warnings: int
    infos: int
    suppressed: int = 0

    @classmethod
    def of(cls, findings: Iterable[Finding], skills: int, suppressed: int = 0) -> Summary:
        counts = Counter(finding.severity for finding in findings)
        return cls(
            skills,
            counts[Severity.ERROR],
            counts[Severity.WARNING],
            counts[Severity.INFO],
            suppressed,
        )


@dataclass(frozen=True)
class RuleDescription:
    id: str
    slug: str
    summary: str


def display_path(path: Path) -> Path:
    """The path as printed: relative to the working directory when it lies inside it."""
    try:
        return Path(os.path.abspath(path)).relative_to(Path.cwd())
    except ValueError:
        return path
