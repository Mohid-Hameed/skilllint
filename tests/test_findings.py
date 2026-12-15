from __future__ import annotations

from pathlib import Path

from skilllint.findings import Finding, Severity


def test_findings_sort_by_path_line_rule():
    def make(path: str, line: int, rule_id: str) -> Finding:
        return Finding(rule_id, Severity.INFO, Path(path), line, "m")

    findings = [make("b", 1, "SL001"), make("a", 5, "SL002"), make("a", 5, "SL001")]
    ordered = sorted(findings, key=lambda finding: finding.sort_key)
    assert [(f.path.name, f.line, f.rule_id) for f in ordered] == [
        ("a", 5, "SL001"),
        ("a", 5, "SL002"),
        ("b", 1, "SL001"),
    ]
