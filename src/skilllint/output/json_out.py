from __future__ import annotations

import json
from collections.abc import Sequence

from skilllint.findings import Finding, Summary, display_path


def render_json(findings: Sequence[Finding], summary: Summary) -> str:
    document = {
        "version": 1,
        "summary": {
            "skills": summary.skills,
            "errors": summary.errors,
            "warnings": summary.warnings,
            "infos": summary.infos,
            "suppressed": summary.suppressed,
        },
        "findings": [
            {
                "rule": finding.rule_id,
                "severity": finding.severity.value,
                "path": display_path(finding.path).as_posix(),
                "line": finding.line,
                "message": finding.message,
            }
            for finding in findings
        ],
    }
    return json.dumps(document, indent=2, sort_keys=True)
