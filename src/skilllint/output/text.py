from __future__ import annotations

from collections.abc import Sequence

from skilllint.findings import Finding, Summary, display_path


def render_text(findings: Sequence[Finding], summary: Summary) -> str:
    lines = [
        f"{display_path(finding.path)}:{finding.line}: "
        f"{finding.severity.value} {finding.rule_id} {_single_line(finding.message)}"
        for finding in findings
    ]
    lines.append(
        f"Checked {summary.skills} skills: {summary.errors} errors, "
        f"{summary.warnings} warnings, {summary.suppressed} suppressed"
    )
    return "\n".join(lines)


def _single_line(message: str) -> str:
    """Escape line breaks that come from user YAML values so each finding stays on one line."""
    return message.replace("\r", "\\r").replace("\n", "\\n")
