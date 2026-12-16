from __future__ import annotations

from pathlib import Path

from conftest import GOOD_DESCRIPTION, findings_for, make_skill

from skilllint.cli import main
from skilllint.findings import Summary
from skilllint.output.text import render_text
from skilllint.rules import run_rules
from skilllint.skill import parse_skill


def test_empty_file_reports_only_sl001(tmp_path):
    findings = findings_for(tmp_path, "")
    assert [(f.rule_id, f.line) for f in findings] == [("SL001", 1)]


def test_empty_frontmatter_without_trailing_newline_misses_both_required_fields(tmp_path):
    findings = findings_for(tmp_path, "---\n---")
    assert [(f.rule_id, f.line) for f in findings] == [("SL003", 1), ("SL004", 1)]


def test_name_of_exactly_64_characters_is_valid(tmp_path):
    name = "a" * 64
    text = f"---\nname: {name}\ndescription: {GOOD_DESCRIPTION}\n---\n"
    assert findings_for(tmp_path, text, folder=name) == []


def test_name_with_leading_trailing_or_doubled_hyphens_is_invalid(tmp_path):
    for name in ("-pdf", "pdf-", "a--b", "-"):
        text = f"---\nname: '{name}'\ndescription: Does a thing.\n---\n"
        findings = findings_for(tmp_path, text, folder=name.strip("-") or "x")
        assert "SL005" in [f.rule_id for f in findings], name


def test_blank_name_and_description_count_as_missing(tmp_path):
    text = "---\nname: ''\ndescription: '   '\n---\n"
    assert [f.rule_id for f in findings_for(tmp_path, text)] == ["SL003", "SL004"]


def test_unclosed_frontmatter_is_reported_as_missing_frontmatter(tmp_path):
    [finding] = findings_for(tmp_path, "---\nname: good\ndescription: d\n")
    assert (finding.rule_id, finding.line) == ("SL001", 1)
    assert finding.message == "SKILL.md has no YAML frontmatter"


def test_symlinked_skill_folder_is_shown_at_its_own_path(tmp_path, monkeypatch):
    real = make_skill(tmp_path, "real-skill", "# none\n").parent
    (tmp_path / "linked").symlink_to(real, target_is_directory=True)
    monkeypatch.chdir(tmp_path)
    findings = run_rules([parse_skill(Path("linked") / "SKILL.md")])
    report = render_text(findings, Summary.of(findings, 1, 0))
    assert report.startswith("linked/SKILL.md:1:")


def test_description_limit_counts_characters_not_bytes(tmp_path):
    padding = "é" * (1024 - len(GOOD_DESCRIPTION) - 1)
    at_limit = f"---\nname: good\ndescription: {GOOD_DESCRIPTION} {padding}\n---\n"
    assert findings_for(tmp_path, at_limit) == []
    over_limit = f"---\nname: good\ndescription: {GOOD_DESCRIPTION} {padding}é\n---\n"
    assert [f.rule_id for f in findings_for(tmp_path, over_limit, folder="good")] == ["SL007"]


def test_unicode_line_separator_does_not_shift_reported_line(tmp_path):
    # U+2028 is not a line break in editors, so `name` is still on file line 3.
    text = '---\ndescription: "Does a thing."\nname: Bad_Name\n---\n'
    [finding] = [f for f in findings_for(tmp_path, text) if f.rule_id == "SL005"]
    assert finding.line == 3


def test_form_feed_in_body_does_not_shift_later_line_numbers(tmp_path):
    text = "---\nname: good\n---\nfirst\x0csecond\nthird\n"
    skill = parse_skill(make_skill(tmp_path, "good", text))
    assert [line_number for line_number, _ in skill.body_lines] == [4, 5]


def test_name_with_embedded_newline_keeps_one_line_per_finding(tmp_path):
    text = '---\nname: "bad\\nname"\ndescription: Does a thing.\n---\n'
    findings = findings_for(tmp_path, text)
    assert len(findings) >= 1
    report_lines = render_text(findings, Summary.of(findings, 1, 0)).splitlines()
    assert len(report_lines) == len(findings) + 1


def test_unreadable_encoding_does_not_crash_the_command(tmp_path, capsys):
    skill_path = make_skill(tmp_path, "good", "placeholder")
    skill_path.write_bytes(b"---\nname: good\ndescription: \xff\xfe broken\n---\n")
    assert main(["check", str(tmp_path)]) == 2
    captured = capsys.readouterr()
    assert str(skill_path) in captured.err
    assert "is not valid UTF-8" in captured.err
