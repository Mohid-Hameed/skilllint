from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from skilllint.findings import Finding, Severity


def render_text(findings: Sequence[Finding], skills_checked: int) -> str:
    lines = [
        f"{_display_path(finding.path)}:{finding.line}: "
        f"{finding.severity.value} {finding.rule_id} {finding.message}"
        for finding in findings
    ]
    errors = sum(1 for finding in findings if finding.severity is Severity.ERROR)
    warnings = sum(1 for finding in findings if finding.severity is Severity.WARNING)
    lines.append(f"Checked {skills_checked} skills: {errors} errors, {warnings} warnings")
    return "\n".join(lines)


def _display_path(path: Path) -> Path:
    try:
        return path.resolve().relative_to(Path.cwd().resolve())
    except ValueError:
        return path
