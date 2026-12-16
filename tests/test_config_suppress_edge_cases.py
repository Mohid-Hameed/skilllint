from __future__ import annotations

import json
import time

import pytest
from conftest import GOOD_DESCRIPTION, make_skill

from skilllint.cli import main
from skilllint.config import CONFIG_NAME
from skilllint.rules import run_rules
from skilllint.skill import parse_skill
from skilllint.suppress import apply_suppressions

HEADER = f"---\nname: good\ndescription: {GOOD_DESCRIPTION}\n---\n"


def suppress(tmp_path, body: str, newline: str = "\n"):
    text = (HEADER + body).replace("\n", newline)
    skill = parse_skill(make_skill(tmp_path, "good", text))
    findings = run_rules([skill])
    kept, suppressed = apply_suppressions(findings, [skill])
    return findings, kept, suppressed


def test_two_next_line_comments_on_one_line_both_apply_to_the_following_line(tmp_path):
    body = (
        "<!-- skilllint-disable-next-line SL101 --> "
        "<!-- skilllint-disable-next-line SL103 -->\nSee `scripts/a.py`.\n"
    )
    findings, kept, suppressed = suppress(tmp_path, body)
    assert any(f.rule_id == "SL101" for f in findings)
    assert not [f for f in kept if f.rule_id in {"SL101", "SL103"}]
    assert suppressed == len(findings) - len(kept) >= 1


def test_whole_file_comment_silences_the_folder_level_finding_on_line_one(tmp_path):
    skill_path = make_skill(
        tmp_path,
        "good",
        HEADER + "<!-- skilllint-disable SL104 -->\nNothing refers to the bundled file.\n",
        files={"assets/unused.txt": "x"},
    )
    skill = parse_skill(skill_path)
    unreferenced = [f for f in run_rules([skill]) if f.rule_id == "SL104"]

    kept, suppressed = apply_suppressions(unreferenced, [skill])

    assert unreferenced
    assert (kept, suppressed) == ([], len(unreferenced))


def test_crlf_file_applies_next_line_comments_to_the_right_line(tmp_path):
    body = "<!-- skilllint-disable-next-line SL101 -->\nSee `scripts/a.py`.\nSee `scripts/b.py`.\n"
    findings, kept, suppressed = suppress(tmp_path, body, newline="\r\n")
    assert [f.line for f in findings if f.rule_id == "SL101"] == [6, 7]
    assert [f.line for f in kept if f.rule_id == "SL101"] == [7]
    assert suppressed == 1


def test_next_line_comment_skips_lines_holding_only_unicode_whitespace(tmp_path):
    body = "<!-- skilllint-disable-next-line SL101 -->\n \n　\nSee `scripts/a.py`.\n"
    _, kept, suppressed = suppress(tmp_path, body)
    assert kept == []
    assert suppressed == 1


def test_repeating_an_id_in_one_comment_counts_each_finding_once(tmp_path):
    body = "<!-- skilllint-disable SL101 SL101 sl101 -->\nSee `scripts/a.py` and `scripts/b.py`.\n"
    findings, kept, suppressed = suppress(tmp_path, body)
    assert kept == []
    assert suppressed == len(findings) == 2


def test_many_next_line_comments_are_processed_in_linear_time(tmp_path):
    body = "<!-- skilllint-disable-next-line SL101 -->\nplain text\n" * 15000
    skill = parse_skill(make_skill(tmp_path, "good", HEADER + body))

    started = time.perf_counter()
    kept, suppressed = apply_suppressions([], [skill])
    elapsed = time.perf_counter() - started

    assert (kept, suppressed) == ([], 0)
    assert elapsed < 1.0


def test_config_found_beside_a_path_with_spaces_and_unicode(tmp_path, capsys):
    root = tmp_path / "équipe notes"
    make_skill(root, "good", "# no frontmatter\n")
    (root / CONFIG_NAME).write_text('disable = ["SL001"]\n', encoding="utf-8")

    code = main(["check", "--format", "json", str(root)])

    assert code == 0
    assert json.loads(capsys.readouterr().out)["findings"] == []


@pytest.mark.parametrize(
    "config_text",
    ['disable = ["SL001", "SL001"]\n', 'disable = ["SL001"]\n[severity]\nSL001 = "info"\n'],
)
def test_duplicate_or_overlapping_config_entries_are_accepted(tmp_path, capsys, config_text):
    make_skill(tmp_path, "good", "# no frontmatter\n")
    (tmp_path / CONFIG_NAME).write_text(config_text, encoding="utf-8")

    code = main(["check", "--format", "json", str(tmp_path)])

    assert code == 0
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert all(item["rule"] != "SL001" for item in findings)
