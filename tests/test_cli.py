import json
from pathlib import Path

import pytest
from conftest import make_skill

from skilllint.cli import main

SAMPLES = Path(__file__).parent.parent / "samples" / "frontmatter"
OVERLAP_SAMPLES = Path(__file__).parent.parent / "samples" / "overlap"
SL003_MESSAGE = "SL003 frontmatter is missing required field 'name'"


def test_version_flag_prints_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert "skilllint 0.1.0" in capsys.readouterr().out


def test_check_prints_empty_summary(capsys, tmp_path):
    assert main(["check", str(tmp_path)]) == 0
    assert capsys.readouterr().out.strip() == "Checked 0 skills: 0 errors, 0 warnings, 0 suppressed"


def test_broken_sample_exits_one_and_reports_sl003(capsys):
    assert main(["check", str(SAMPLES)]) == 1
    output = capsys.readouterr().out
    assert SL003_MESSAGE in output
    assert "broken-name" in output
    assert "pdf-tools" not in output
    assert "Checked 2 skills: 1 errors, 0 warnings, 0 suppressed" in output


def test_exit_zero_still_prints_findings(capsys):
    assert main(["check", str(SAMPLES), "--exit-zero"]) == 0
    assert SL003_MESSAGE in capsys.readouterr().out


def test_valid_sample_exits_zero(capsys):
    assert main(["check", str(SAMPLES / "pdf-tools")]) == 0
    assert capsys.readouterr().out.strip() == "Checked 1 skills: 0 errors, 0 warnings, 0 suppressed"


def test_overlap_sample_reports_sl204_once_on_the_later_skill(capsys):
    assert main(["check", str(OVERLAP_SAMPLES), "--exit-zero"]) == 0
    lines = capsys.readouterr().out.splitlines()
    overlap_lines = [line for line in lines if "SL204" in line]
    assert len(overlap_lines) == 1
    assert "SL204 description overlaps with skill 'pdf-helper'" in overlap_lines[0]
    assert "pdf-tools" in overlap_lines[0]
    assert not any("SL1" in line or "SL0" in line for line in lines)


REFERENCE_SAMPLES = Path(__file__).parent.parent / "samples" / "references"
INFO_ONLY_SKILL = """\
---
name: tidy
description: Converts files between formats. Use when the user asks for a conversion.
owner: someone
---
"""


@pytest.mark.parametrize(
    ("fail_on", "expected_exit"),
    [("error", 1), ("warning", 1), ("info", 1), ("never", 0)],
)
def test_fail_on_threshold_against_a_sample_with_an_error_and_an_info(
    fail_on, expected_exit, capsys
):
    assert main(["check", str(REFERENCE_SAMPLES), "--fail-on", fail_on]) == expected_exit
    assert "SL101" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("fail_on", "expected_exit"),
    [("error", 0), ("warning", 1), ("info", 1), ("never", 0)],
)
def test_fail_on_threshold_against_a_sample_with_only_a_warning(fail_on, expected_exit, capsys):
    assert main(["check", str(OVERLAP_SAMPLES), "--fail-on", fail_on]) == expected_exit


@pytest.mark.parametrize(
    ("fail_on", "expected_exit"),
    [("error", 0), ("warning", 0), ("info", 1), ("never", 0)],
)
def test_fail_on_threshold_against_a_skill_with_only_an_info(
    fail_on, expected_exit, tmp_path, capsys
):
    skill_path = make_skill(tmp_path, "tidy", INFO_ONLY_SKILL)
    assert main(["check", str(skill_path), "--fail-on", fail_on]) == expected_exit


def test_default_threshold_is_error(capsys):
    assert main(["check", str(OVERLAP_SAMPLES)]) == 0
    assert main(["check", str(REFERENCE_SAMPLES)]) == 1


def test_exit_zero_overrides_fail_on(capsys):
    assert main(["check", str(REFERENCE_SAMPLES), "--fail-on", "info", "--exit-zero"]) == 0


def test_json_format_prints_the_documented_document(capsys):
    assert main(["check", str(REFERENCE_SAMPLES), "--format", "json", "--exit-zero"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["version"] == 1
    assert document["summary"] == {
        "skills": 1,
        "errors": 1,
        "warnings": 0,
        "infos": 1,
        "suppressed": 0,
    }
    assert [finding["rule"] for finding in document["findings"]] == ["SL104", "SL101"]
    assert all("\\" not in finding["path"] for finding in document["findings"])


def test_sarif_format_lists_every_rule_and_the_results(capsys):
    assert main(["check", str(REFERENCE_SAMPLES), "--format", "sarif", "--exit-zero"]) == 0
    output = capsys.readouterr().out
    assert '"version": "2.1.0"' in output
    run = json.loads(output)["runs"][0]
    assert {rule["id"] for rule in run["tool"]["driver"]["rules"]} >= {"SL001", "SL101", "SL204"}
    assert [result["level"] for result in run["results"]] == ["note", "error"]


def test_machine_formats_still_set_the_exit_code(capsys):
    assert main(["check", str(REFERENCE_SAMPLES), "--format", "json"]) == 1
    assert main(["check", str(REFERENCE_SAMPLES), "--format", "sarif"]) == 1


def test_unknown_format_or_threshold_is_a_usage_error(capsys):
    for flag, value in [("--format", "xml"), ("--fail-on", "fatal")]:
        with pytest.raises(SystemExit) as exit_info:
            main(["check", str(REFERENCE_SAMPLES), flag, value])
        assert exit_info.value.code == 2


def test_missing_path_is_a_usage_error(capsys, tmp_path):
    assert main(["check", str(tmp_path / "nope")]) == 2
    assert "does not exist" in capsys.readouterr().err
