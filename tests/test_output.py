from __future__ import annotations

import json
from pathlib import Path

from skilllint import __version__
from skilllint.findings import Finding, RuleDescription, Severity, Summary
from skilllint.output.json_out import render_json
from skilllint.output.sarif import render_sarif

FINDINGS = [
    Finding("SL003", Severity.ERROR, Path("skills") / "pdf" / "SKILL.md", 2, "no name"),
    Finding("SL101", Severity.WARNING, Path("skills") / "pdf" / "SKILL.md", 9, "gone"),
    Finding("SL201", Severity.INFO, Path("skills") / "ocr" / "SKILL.md", 3, "short"),
]
RULES = [
    RuleDescription("SL003", "missing-name", "Frontmatter has no name"),
    RuleDescription("SL101", "missing-file", "Referenced file does not exist"),
]


def test_summary_counts_each_severity():
    assert Summary.of(FINDINGS, skills=2, suppressed=0) == Summary(
        skills=2, errors=1, warnings=1, infos=1, suppressed=0
    )


def test_json_has_documented_shape():
    summary = Summary.of(FINDINGS, skills=2, suppressed=3)
    text = render_json(FINDINGS, summary)
    document = json.loads(text)

    assert document["version"] == 1
    assert document["summary"] == {
        "skills": 2,
        "errors": 1,
        "warnings": 1,
        "infos": 1,
        "suppressed": 3,
    }
    assert document["findings"][0] == {
        "rule": "SL003",
        "severity": "error",
        "path": "skills/pdf/SKILL.md",
        "line": 2,
        "message": "no name",
    }
    assert [finding["severity"] for finding in document["findings"]] == [
        "error",
        "warning",
        "info",
    ]
    assert text == json.dumps(document, indent=2, sort_keys=True)


def test_json_without_findings_has_an_empty_list():
    document = json.loads(render_json([], Summary(0, 0, 0, 0, 0)))

    assert document["findings"] == []
    assert document["summary"]["skills"] == 0


def test_sarif_has_schema_version_and_driver():
    document = json.loads(render_sarif(FINDINGS, RULES))

    assert document["version"] == "2.1.0"
    assert document["$schema"].endswith("sarif-2.1.0.json")
    assert len(document["runs"]) == 1
    driver = document["runs"][0]["tool"]["driver"]
    assert driver["name"] == "skilllint"
    assert driver["version"] == __version__
    assert driver["rules"][0] == {
        "id": "SL003",
        "name": "missing-name",
        "shortDescription": {"text": "Frontmatter has no name"},
    }


def test_sarif_maps_info_to_note():
    results = json.loads(render_sarif(FINDINGS, RULES))["runs"][0]["results"]

    assert [result["level"] for result in results] == ["error", "warning", "note"]


def test_sarif_result_points_at_a_forward_slash_uri_and_line():
    result = json.loads(render_sarif(FINDINGS, RULES))["runs"][0]["results"][1]

    assert result["ruleId"] == "SL101"
    assert result["message"] == {"text": "gone"}
    location = result["locations"][0]["physicalLocation"]
    assert location["artifactLocation"]["uri"] == "skills/pdf/SKILL.md"
    assert location["region"] == {"startLine": 9}


def test_sarif_is_indented_with_two_spaces():
    text = render_sarif([], RULES)

    assert text.splitlines()[1] == '  "$schema": "https://json.schemastore.org/sarif-2.1.0.json",'
