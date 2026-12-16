from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.parse import unquote

import pytest
from conftest import GOOD_DESCRIPTION, make_skill

from skilllint.cli import main
from skilllint.findings import Finding, RuleDescription, Severity, Summary
from skilllint.output.json_out import render_json
from skilllint.output.sarif import render_sarif

MALFORMED_SKILLS = {
    "empty": "",
    "only-fence": "---\n",
    "unclosed": "---\nname: unclosed\n",
    "empty-frontmatter": "---\n---\n",
    "no-frontmatter": "# Just a heading\n",
}


def run_machine_format(output_format: str, *args: str, capsys) -> tuple[int, dict]:
    exit_code = main(["check", *args, "--format", output_format])
    return exit_code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("output_format", ["json", "sarif"])
def test_every_finding_line_is_at_least_one_even_for_empty_and_truncated_files(
    output_format, tmp_path, capsys
):
    for folder, text in MALFORMED_SKILLS.items():
        make_skill(tmp_path, folder, text)

    _, document = run_machine_format(output_format, str(tmp_path), capsys=capsys)

    if output_format == "json":
        lines = [finding["line"] for finding in document["findings"]]
    else:
        results = document["runs"][0]["results"]
        lines = [r["locations"][0]["physicalLocation"]["region"]["startLine"] for r in results]
    assert lines
    assert min(lines) >= 1


def test_unicode_and_space_in_folder_name_survive_both_machine_formats(tmp_path, capsys):
    folder = "résumé 日本 tool"
    skill_path = make_skill(tmp_path, folder, "---\nname: other\n---\n")

    _, json_document = run_machine_format("json", str(skill_path), capsys=capsys)
    _, sarif_document = run_machine_format("sarif", str(skill_path), capsys=capsys)

    json_paths = {finding["path"] for finding in json_document["findings"]}
    sarif_uris = {
        result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        for result in sarif_document["runs"][0]["results"]
    }
    assert json_paths == {f"{skill_path.parent}/SKILL.md"}
    assert {unquote(uri) for uri in sarif_uris} == {f"file://{path}" for path in json_paths}
    assert all("résumé" not in uri and " " not in uri for uri in sarif_uris)


def test_sarif_sends_a_space_in_a_relative_path_as_percent_20():
    finding = Finding("SL101", Severity.ERROR, Path("skills/vague skill/SKILL.md"), 2, "m")

    result = json.loads(render_sarif([finding], []))["runs"][0]["results"][0]

    location = result["locations"][0]["physicalLocation"]["artifactLocation"]
    assert location["uri"] == "skills/vague%20skill/SKILL.md"


def test_message_with_newlines_quotes_and_unicode_round_trips_in_both_formats():
    message = 'line one\nline "two"\r\n\ttab ✓   \\ back'
    finding = Finding("SL005", Severity.ERROR, Path("a") / "SKILL.md", 3, message)
    rules = [RuleDescription("SL005", "bad-name", "Name is invalid")]

    json_message = json.loads(render_json([finding], Summary.of([finding], 1)))["findings"][0]
    sarif_result = json.loads(render_sarif([finding], rules))["runs"][0]["results"][0]

    assert json_message["message"] == message
    assert sarif_result["message"]["text"] == message


def test_json_counts_match_the_findings_for_a_large_number_of_findings():
    findings = [
        Finding("SL101", severity, Path("skills") / f"s{index}" / "SKILL.md", index + 1, "m")
        for index in range(1500)
        for severity in (Severity.ERROR, Severity.WARNING, Severity.INFO)
    ]

    document = json.loads(render_json(findings, Summary.of(findings, skills=1500)))

    assert document["summary"] == {"skills": 1500, "errors": 1500, "warnings": 1500, "infos": 1500}
    assert len(document["findings"]) == 4500
    assert document["findings"][0]["path"] == "skills/s0/SKILL.md"


def test_sarif_with_no_findings_still_lists_rules_and_an_empty_results_array():
    rules = [RuleDescription("SL003", "missing-name", "Frontmatter has no name")]

    run = json.loads(render_sarif([], rules))["runs"][0]

    assert run["results"] == []
    assert [rule["id"] for rule in run["tool"]["driver"]["rules"]] == ["SL003"]


def test_every_sarif_result_rule_id_is_declared_in_the_driver_rules(tmp_path, capsys):
    for folder, text in MALFORMED_SKILLS.items():
        make_skill(tmp_path, folder, text)
    make_skill(
        tmp_path,
        "refs",
        f"---\nname: refs\ndescription: {GOOD_DESCRIPTION}\n---\nRun `scripts/gone.py`.\n",
    )

    _, document = run_machine_format("sarif", str(tmp_path), capsys=capsys)

    run = document["runs"][0]
    declared = [rule["id"] for rule in run["tool"]["driver"]["rules"]]
    assert len(declared) == len(set(declared))
    assert {result["ruleId"] for result in run["results"]} <= set(declared)


def test_a_missing_file_named_twice_on_one_line_is_reported_once_in_json(tmp_path, capsys):
    body = "Run `scripts/a.py` then `scripts/a.py`; see [x](references/b.md) [y](references/b.md)\n"
    make_skill(
        tmp_path,
        "twice",
        f"---\nname: twice\ndescription: {GOOD_DESCRIPTION}\n---\n{body}",
    )

    exit_code, document = run_machine_format("json", str(tmp_path), capsys=capsys)

    missing = [finding["message"] for finding in document["findings"] if finding["rule"] == "SL101"]
    assert exit_code == 1
    assert sorted(missing) == [
        "referenced file does not exist: references/b.md",
        "referenced file does not exist: scripts/a.py",
    ]


def test_a_very_long_line_is_checked_quickly_and_reported_as_valid_json(tmp_path, capsys):
    body = "see [notes](references/notes.md) " * 3000 + "\n"
    make_skill(
        tmp_path,
        "long",
        f"---\nname: long\ndescription: {GOOD_DESCRIPTION}\n---\n{body}",
    )

    started = time.monotonic()
    exit_code, document = run_machine_format("json", str(tmp_path), capsys=capsys)

    assert time.monotonic() - started < 10
    assert exit_code == 1
    assert document["summary"]["skills"] == 1
    assert document["summary"]["errors"] == len(document["findings"])
