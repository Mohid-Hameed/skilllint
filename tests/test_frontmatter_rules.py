from __future__ import annotations

import pytest
from conftest import GOOD_DESCRIPTION, findings_for, make_skill

from skilllint.rules import RULES, run_rules
from skilllint.skill import parse_skill

VALID = f"---\nname: good\ndescription: {GOOD_DESCRIPTION}\n---\nBody\n"


def messages_for(tmp_path, text, rule_id, folder="good"):
    return [
        (f.line, f.message) for f in findings_for(tmp_path, text, folder) if f.rule_id == rule_id
    ]


def test_valid_skill_has_no_findings(tmp_path):
    assert findings_for(tmp_path, VALID) == []


def test_all_rules_are_registered_in_order():
    assert [rule_id for rule_id in RULES if rule_id.startswith("SL0")] == [
        f"SL00{n}" for n in range(1, 9)
    ]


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
            "name 'Bad_Name' must be lowercase letters, digits and hyphens, at most 64 characters",
        )
    ]


def test_sl005_name_over_64_characters(tmp_path):
    name = "a" * 65
    text = f"---\nname: {name}\ndescription: Does a thing.\n---\n"
    assert len(messages_for(tmp_path, text, "SL005", folder=name)) == 1


@pytest.mark.parametrize("name_value", ["[a, b]", "{a: 1}"])
def test_collection_name_is_one_sl005_finding_and_no_sl006(name_value, tmp_path):
    text = f"---\nname: {name_value}\ndescription: {GOOD_DESCRIPTION}\n---\n"
    findings = findings_for(tmp_path, text, folder="listed")
    name_findings = [f for f in findings if f.rule_id in {"SL005", "SL006"}]
    assert [(f.rule_id, f.line, f.message) for f in name_findings] == [
        ("SL005", 2, "name must be a string, not a list or mapping")
    ]


def test_yaml_alias_bomb_in_name_is_reported_without_echoing_it(tmp_path):
    levels = [f"l{depth}: &l{depth} [{', '.join([f'*l{depth - 1}'] * 9)}]" for depth in range(1, 7)]
    frontmatter = "\n".join(["l0: &l0 [x, x, x, x, x, x, x, x, x]", *levels, "name: *l6"])
    text = f"---\n{frontmatter}\ndescription: {GOOD_DESCRIPTION}\n---\n"
    messages = [f.message for f in findings_for(tmp_path, text, folder="bomb")]
    assert "name must be a string, not a list or mapping" in messages
    assert all(len(message) < 200 for message in messages)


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
