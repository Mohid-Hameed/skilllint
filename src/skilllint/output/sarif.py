from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import quote

from skilllint import __version__
from skilllint.findings import Finding, RuleDescription, Severity, display_path

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"

# SARIF has no "info" level; "note" is its lowest-severity result level.
_LEVELS = {Severity.ERROR: "error", Severity.WARNING: "warning", Severity.INFO: "note"}


def render_sarif(findings: Sequence[Finding], rules: Sequence[RuleDescription]) -> str:
    document = {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "skilllint",
                        "version": __version__,
                        "rules": [
                            {
                                "id": rule.id,
                                "name": rule.slug,
                                "shortDescription": {"text": rule.summary},
                            }
                            for rule in rules
                        ],
                    }
                },
                "results": [_result(finding) for finding in findings],
            }
        ],
    }
    return json.dumps(document, indent=2)


def _artifact_uri(path: Path) -> str:
    """Encode a path as a URI reference; an absolute path would otherwise read as `C:/` scheme."""
    shown = display_path(path)
    if shown.is_absolute():
        return shown.as_uri()
    return quote(shown.as_posix())


def _result(finding: Finding) -> dict[str, object]:
    return {
        "ruleId": finding.rule_id,
        "level": _LEVELS[finding.severity],
        "message": {"text": finding.message},
        "locations": [
            {
                "physicalLocation": {
                    "artifactLocation": {"uri": _artifact_uri(finding.path)},
                    "region": {"startLine": finding.line},
                }
            }
        ],
    }
