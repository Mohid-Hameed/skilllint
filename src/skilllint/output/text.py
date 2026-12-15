from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from skilllint.findings import Finding, Severity


def render_text(findings: Sequence[Finding], skills_checked: int) -> str:
    lines = [
        f"{_display_path(finding.path)}:{finding.line}: "
        f"{finding.severity.value} {finding.rule_id} {_single_line(finding.message)}"
        for finding in findings
    ]
    errors = sum(1 for finding in findings if finding.severity is Severity.ERROR)
    warnings = sum(1 for finding in findings if finding.severity is Severity.WARNING)
    lines.append(f"Checked {skills_checked} skills: {errors} errors, {warnings} warnings")
    return "\n".join(lines)


def _single_line(message: str) -> str:
    """Escape line breaks that come from user YAML values so each finding stays on one line."""
    return message.replace("\r", "\\r").replace("\n", "\\n")


def _display_path(path: Path) -> Path:
    try:
        return Path(os.path.abspath(path)).relative_to(Path(os.path.abspath(Path.cwd())))
    except ValueError:
        return path
