from __future__ import annotations

import enum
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
