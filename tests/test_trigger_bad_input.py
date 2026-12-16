from __future__ import annotations

import pytest
from conftest import findings_for, make_skill

from skilllint.cli import main
from skilllint.rules import run_rules
from skilllint.skill import parse_skill


def trigger_findings(tmp_path, frontmatter_lines, folder="good"):
    text = f"---\nname: {folder}\n{frontmatter_lines}\n---\n# Body\n"
    return [
        (f.rule_id, f.line)
        for f in findings_for(tmp_path, text, folder)
        if f.rule_id.startswith("SL2")
    ]


@pytest.mark.parametrize(
    "description_lines",
    [
        "description:\n  - Extract text from PDF files\n  - Use when asked",
        "description:\n  text: Extract text from PDF files",
        "description: 2024-01-31",
        "description: true",
        "description: ~",
        "description: ''",
        "description:     ",
    ],
    ids=["list", "mapping", "date", "bool", "null", "empty-quotes", "blank"],
)
def test_description_that_is_not_text_gets_no_trigger_findings_and_no_crash(
    tmp_path, description_lines
):
    assert trigger_findings(tmp_path, description_lines) == []


def test_invalid_yaml_in_frontmatter_gets_no_trigger_findings(tmp_path):
    assert trigger_findings(tmp_path, "description: [unclosed\nother: x") == []


def test_finding_points_at_the_description_key_when_it_is_quoted_or_has_a_space_before_colon(
    tmp_path,
):
    assert trigger_findings(tmp_path / "q", '"description": Short') == [
        ("SL201", 3),
        ("SL203", 3),
    ]
    assert trigger_findings(tmp_path / "s", "description : Short") == [
        ("SL201", 3),
        ("SL203", 3),
    ]


def test_description_key_inside_a_nested_mapping_is_not_used_as_the_line(tmp_path):
    lines = "metadata:\n  description: nested\ndescription: Short"
    assert trigger_findings(tmp_path, lines) == [("SL201", 5), ("SL203", 5)]


def test_description_text_inside_a_multiline_quoted_value_is_not_taken_for_the_key(tmp_path):
    lines = 'notes: "first\n  description: fake"\ndescription: Short'
    assert trigger_findings(tmp_path, lines) == [("SL201", 5), ("SL203", 5)]


def test_overlap_check_survives_a_mix_of_valid_and_broken_skills(tmp_path):
    good = (
        "---\nname: {0}\ndescription: Extract text and tables from PDF files and merge them\n---\n"
    )
    skills = [
        parse_skill(make_skill(tmp_path, "a-skill", good.format("a-skill"))),
        parse_skill(make_skill(tmp_path, "b-broken", "---\nname: [oops\n---\n")),
        parse_skill(make_skill(tmp_path, "c-empty", "")),
        parse_skill(make_skill(tmp_path, "d-skill", good.format("d-skill"))),
        parse_skill(make_skill(tmp_path, "e-list", "---\nname: e\ndescription: [a, b]\n---\n")),
    ]
    overlaps = [f for f in run_rules(skills) if f.rule_id == "SL204"]
    assert [(f.path.parent.name, f.message) for f in overlaps] == [
        ("d-skill", "description overlaps with skill 'a-skill' (similarity 1.00)")
    ]


def test_cli_reports_trigger_findings_without_a_traceback_for_odd_descriptions(tmp_path, capsys):
    make_skill(tmp_path, "odd", "---\nname: odd\ndescription: {a: 1}\n---\n")
    make_skill(tmp_path, "empty-text", "---\nname: empty-text\ndescription: ''\n---\n")
    exit_code = main(["check", str(tmp_path), "--exit-zero"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Traceback" not in captured.err + captured.out
    assert "SL201" not in captured.out
