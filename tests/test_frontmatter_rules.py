from __future__ import annotations

from conftest import make_skill

from skilllint.rules import RULES, run_rules
from skilllint.skill import parse_skill

VALID = "---\nname: good\ndescription: Does a thing. Use when asked.\n---\nBody\n"


def findings_for(tmp_path, text, folder="good"):
    return run_rules([parse_skill(make_skill(tmp_path, folder, text))])


def messages_for(tmp_path, text, rule_id, folder="good"):
    return [
        (f.line, f.message) for f in findings_for(tmp_path, text, folder) if f.rule_id == rule_id
    ]


def test_valid_skill_has_no_findings(tmp_path):
    assert findings_for(tmp_path, VALID) == []


def test_all_rules_are_registered_in_order():
    assert list(RULES) == [f"SL00{n}" for n in range(1, 9)]


def test_sl001_no_frontmatter(tmp_path):
    findings = findings_for(tmp_path, "# Just markdown\n")
    assert [(f.rule_id, f.line, f.message) for f in findings] == [
        ("SL001", 1, "SKILL.md has no YAML frontmatter")
    ]


def test_sl002_invalid_yaml_uses_file_line(tmp_path):
    text = "---\nname: good\ndescription: [unclosed\n---\n"
    [(line, message)] = messages_for(tmp_path, text, "SL002")
    assert line >= 3
    assert message.startswith("frontmatter is not valid YAML: ")


def test_sl002_non_mapping_yaml(tmp_path):
    [(line, message)] = messages_for(tmp_path, "---\n- a\n- b\n---\n", "SL002")
    assert line == 2
    assert message.startswith("frontmatter is not valid YAML: ")


def test_sl002_suppresses_field_rules(tmp_path):
    findings = findings_for(tmp_path, "---\n- a\n---\n")
    assert [f.rule_id for f in findings] == ["SL002"]


def test_sl003_missing_name(tmp_path):
    text = "---\ndescription: Does a thing.\n---\n"
    assert messages_for(tmp_path, text, "SL003") == [
        (1, "frontmatter is missing required field 'name'")
    ]


def test_sl004_missing_description(tmp_path):
    text = "---\nname: good\n---\n"
    assert messages_for(tmp_path, text, "SL004") == [
        (1, "frontmatter is missing required field 'description'")
    ]


def test_sl005_invalid_name_points_at_name_line(tmp_path):
    text = "---\ndescription: Does a thing.\nname: Bad_Name\n---\n"
    assert messages_for(tmp_path, text, "SL005") == [
        (
            3,
            "name 'Bad_Name' must be lowercase letters and digits separated by single hyphens, "
            "at most 64 characters",
        )
    ]


def test_sl005_name_over_64_characters(tmp_path):
    name = "a" * 65
    text = f"---\nname: {name}\ndescription: Does a thing.\n---\n"
    assert len(messages_for(tmp_path, text, "SL005", folder=name)) == 1


def test_sl006_name_differs_from_folder(tmp_path):
    assert messages_for(tmp_path, VALID, "SL006", folder="other") == [
        (2, "name 'good' does not match folder name 'other'")
    ]


def test_sl007_description_too_long(tmp_path):
    text = f"---\nname: good\ndescription: {'x' * 1025}\n---\n"
    assert messages_for(tmp_path, text, "SL007") == [
        (3, "description is longer than 1024 characters")
    ]


def test_sl007_description_at_limit_is_fine(tmp_path):
    text = f"---\nname: good\ndescription: {'x' * 1024}\n---\n"
    assert messages_for(tmp_path, text, "SL007") == []


def test_sl008_unknown_key(tmp_path):
    text = "---\nname: good\ndescription: Does a thing.\nversion: 2\nlicense: MIT\n---\n"
    assert messages_for(tmp_path, text, "SL008") == [(4, "unknown frontmatter key 'version'")]


def test_findings_are_sorted_across_skills(tmp_path):
    first = parse_skill(make_skill(tmp_path, "b-skill", "# none\n"))
    second = parse_skill(make_skill(tmp_path, "a-skill", "# none\n"))
    paths = [f.path for f in run_rules([first, second])]
    assert paths == [second.path, first.path]
