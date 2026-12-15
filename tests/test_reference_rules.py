from __future__ import annotations

from pathlib import Path

from conftest import make_skill

from skilllint.rules import run_rules
from skilllint.skill import parse_skill

FRONTMATTER = "---\nname: good\ndescription: Does a thing. Use when needed.\n---\n"


def messages_for(tmp_path: Path, body: str, rule_id: str, files: dict[str, str] | None = None):
    skill_path = make_skill(tmp_path, "good", FRONTMATTER + body, files)
    return [
        (finding.line, finding.message)
        for finding in run_rules([parse_skill(skill_path)])
        if finding.rule_id == rule_id
    ]


def test_sl101_reports_missing_script_with_its_line(tmp_path):
    body = "Run `python scripts/convert.py` now.\n"
    assert messages_for(tmp_path, body, "SL101") == [
        (5, "referenced file does not exist: scripts/convert.py")
    ]


def test_sl101_accepts_existing_files_of_every_kind(tmp_path):
    body = (
        "Run `python scripts/build.py`.\n"
        "See [guide](references/format.md).\n"
        "```\npython ./scripts/build.py\n```\n"
    )
    files = {"scripts/build.py": "x", "references/format.md": "x"}
    assert messages_for(tmp_path, body, "SL101", files) == []


def test_sl101_ignores_prefixes_that_are_not_in_the_folder(tmp_path):
    body = "Edit `src/app.py` and `/usr/bin/env`.\n"
    assert messages_for(tmp_path, body, "SL101") == []


def test_sl101_checks_top_level_folders_that_exist(tmp_path):
    body = "Open `data/input.csv`.\n"
    assert messages_for(tmp_path, body, "SL101", {"data/other.csv": "x"}) == [
        (5, "referenced file does not exist: data/input.csv")
    ]


def test_sl101_checks_top_level_files_that_exist(tmp_path):
    body = "Read `notes.md` and `missing/x.py`.\n"
    assert messages_for(tmp_path, body, "SL101", {"notes.md": "x"}) == []


def test_sl101_reports_missing_link_target_and_fenced_token(tmp_path):
    body = "[a](assets/logo.png)\n```sh\nbash scripts/run.sh\n```\n"
    assert messages_for(tmp_path, body, "SL101") == [
        (5, "referenced file does not exist: assets/logo.png"),
        (7, "referenced file does not exist: scripts/run.sh"),
    ]


def test_sl101_does_not_report_escaping_paths(tmp_path):
    assert messages_for(tmp_path, "[x](../shared/a.md)\n", "SL101") == []


def test_sl101_normalizes_dot_segments(tmp_path):
    body = "Run `scripts/../scripts/build.py`.\n"
    assert messages_for(tmp_path, body, "SL101", {"scripts/build.py": "x"}) == []


def test_sl102_reports_parent_and_absolute_link_targets(tmp_path):
    body = "[a](../shared/a.md)\n[b](/etc/hosts)\n[c](references/ok.md)\n[d](sub/../../x.md)\n"
    assert messages_for(tmp_path, body, "SL102", {"references/ok.md": "x"}) == [
        (5, "reference escapes the skill folder: ../shared/a.md"),
        (6, "reference escapes the skill folder: /etc/hosts"),
        (8, "reference escapes the skill folder: sub/../../x.md"),
    ]


def test_sl102_ignores_paths_in_code(tmp_path):
    body = "Run `cat ../notes.md` and `ls /tmp/out.txt`.\n"
    assert messages_for(tmp_path, body, "SL102") == []


def test_report_builder_sample_reports_only_the_missing_script():
    sample = Path(__file__).parent.parent / "samples/references/report-builder/SKILL.md"
    findings = [f for f in run_rules([parse_skill(sample)]) if f.rule_id.startswith("SL1")]
    assert [(f.rule_id, f.message) for f in findings] == [
        ("SL101", "referenced file does not exist: scripts/convert.py")
    ]
