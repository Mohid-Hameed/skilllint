from __future__ import annotations

import pytest
from conftest import GOOD_DESCRIPTION, make_skill

from skilllint.findings import Finding
from skilllint.rules import run_rules
from skilllint.skill import parse_skill
from skilllint.suppress import apply_suppressions

HEADER = f"---\nname: good\ndescription: {GOOD_DESCRIPTION}\n---\n"


def check(
    tmp_path, body: str, newline: str = "\n", files: dict[str, str] | None = None
) -> tuple[list[Finding], int, list[Finding]]:
    text = (HEADER + body).replace("\n", newline)
    skill = parse_skill(make_skill(tmp_path, "good", text, files))
    findings = run_rules([skill])
    kept, suppressed = apply_suppressions(findings, [skill])
    return kept, suppressed, findings


def ids(findings: list[Finding]) -> list[str]:
    return [finding.rule_id for finding in findings]


def test_without_comments_nothing_is_suppressed(tmp_path):
    kept, suppressed, findings = check(tmp_path, "See `scripts/missing.py`.\n")
    assert ids(findings) == ["SL101"]
    assert (kept, suppressed) == (findings, 0)


def test_disable_comment_silences_listed_rules_for_the_whole_file(tmp_path):
    body = "<!-- skilllint-disable SL101 SL103 -->\nSee `scripts/missing.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)
    assert ids(findings) == ["SL101"]
    assert (kept, suppressed) == ([], 1)


def test_disable_comment_leaves_other_rules_alone(tmp_path):
    body = "<!-- skilllint-disable SL104 -->\nSee `scripts/missing.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)
    assert (kept, suppressed) == (findings, 0)


def test_disable_without_ids_silences_every_rule(tmp_path):
    kept, suppressed, findings = check(
        tmp_path, "<!-- skilllint-disable -->\nSee `scripts/missing.py` and `assets/gone.txt`.\n"
    )
    assert ids(findings) == ["SL101", "SL101"]
    assert (kept, suppressed) == ([], 2)


def test_disable_can_come_after_the_finding(tmp_path):
    body = "See `scripts/missing.py`.\n\n<!-- skilllint-disable SL101 -->\n"
    kept, suppressed, _ = check(tmp_path, body)
    assert (kept, suppressed) == ([], 1)


def test_next_line_comment_silences_only_the_following_line(tmp_path):
    body = (
        "<!-- skilllint-disable-next-line SL101 -->\nSee `scripts/one.py`.\nSee `scripts/two.py`.\n"
    )
    kept, suppressed, findings = check(tmp_path, body)
    assert [f.line for f in findings if f.rule_id == "SL101"] == [6, 7]
    assert [f.line for f in kept if f.rule_id == "SL101"] == [7]
    assert suppressed == 1


def test_next_line_comment_skips_blank_lines(tmp_path):
    body = "<!-- skilllint-disable-next-line SL101 -->\n\n   \nSee `scripts/one.py`.\n"
    kept, suppressed, _ = check(tmp_path, body)
    assert (kept, suppressed) == ([], 1)


def test_next_line_comment_only_silences_listed_rules(tmp_path):
    body = "<!-- skilllint-disable-next-line SL104 -->\nSee `scripts/one.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)
    assert (kept, suppressed) == (findings, 0)


def test_next_line_without_ids_silences_every_rule_on_that_line(tmp_path):
    body = "<!-- skilllint-disable-next-line -->\nSee `scripts/one.py` and `scripts/two.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)
    assert ids(findings) == ["SL101", "SL101"]
    assert (kept, suppressed) == ([], 2)


def test_next_line_comment_at_end_of_file_silences_nothing(tmp_path):
    kept, suppressed, findings = check(
        tmp_path, "See `scripts/one.py`.\n<!-- skilllint-disable-next-line SL101 -->\n"
    )
    assert (kept, suppressed) == (findings, 0)


def test_rule_ids_in_comments_are_case_insensitive(tmp_path):
    kept, suppressed, _ = check(tmp_path, "<!-- skilllint-disable sl101 -->\nSee `scripts/x.py`.\n")
    assert (kept, suppressed) == ([], 1)


def test_comments_only_apply_to_their_own_skill(tmp_path):
    silent = parse_skill(
        make_skill(tmp_path, "good", HEADER + "<!-- skilllint-disable -->\nSee `scripts/a.py`.\n")
    )
    loud = parse_skill(
        make_skill(
            tmp_path,
            "other",
            HEADER.replace("name: good", "name: other") + "See `scripts/b.py`.\n",
        )
    )
    findings = run_rules([silent, loud])
    kept, suppressed = apply_suppressions(findings, [silent, loud])
    assert sorted((f.rule_id, f.path.parent.name) for f in findings) == [
        ("SL101", "good"),
        ("SL101", "other"),
        ("SL204", "other"),
    ]
    assert sorted((f.rule_id, f.path.parent.name) for f in kept) == [
        ("SL101", "other"),
        ("SL204", "other"),
    ]
    assert suppressed == 1


@pytest.mark.parametrize(
    "body",
    [
        "Add `<!-- skilllint-disable -->` to a file.\nSee `scripts/missing.py`.\n",
        "```markdown\n<!-- skilllint-disable -->\n```\nSee `scripts/missing.py`.\n",
        "~~~\n<!-- skilllint-disable-next-line -->\n~~~\nSee `scripts/missing.py`.\n",
        "`<!-- skilllint-disable-next-line -->`\nSee `scripts/missing.py`.\n",
    ],
)
def test_directive_quoted_as_an_example_suppresses_nothing(tmp_path, body):
    kept, suppressed, findings = check(tmp_path, body)
    assert "SL101" in ids(findings)
    assert (kept, suppressed) == (findings, 0)


def test_directive_after_a_closed_fence_still_applies(tmp_path):
    body = "```\nexample\n```\n<!-- skilllint-disable SL101 -->\nSee `scripts/x.py`.\n"
    kept, suppressed, _ = check(tmp_path, body)
    assert (kept, suppressed) == ([], 1)


def test_comma_separated_ids_are_reported_and_silence_nothing(tmp_path, capsys):
    body = "<!-- skilllint-disable SL101, SL103 -->\nSee `scripts/missing.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)

    assert (kept, suppressed) == (findings, 0)
    warning = capsys.readouterr().err
    assert "SKILL.md:5: ignoring malformed comment" in warning
    assert "SL101, SL103" in warning


def test_unknown_rule_id_in_a_comment_is_reported_and_known_ids_still_apply(tmp_path, capsys):
    body = "<!-- skilllint-disable SL999 SL101 -->\nSee `scripts/missing.py`.\n"
    kept, suppressed, _ = check(tmp_path, body)

    assert (kept, suppressed) == ([], 1)
    warning = capsys.readouterr().err
    assert "SKILL.md:5: unknown rule ID 'SL999'" in warning
    assert "SL101'" not in warning


def test_well_formed_comments_print_no_warning(tmp_path, capsys):
    check(tmp_path, "<!-- skilllint-disable -->\n<!-- skilllint-disable-next-line SL101 -->\n")
    assert capsys.readouterr().err == ""


def test_two_next_line_comments_on_one_line_both_apply_to_the_following_line(tmp_path):
    body = (
        "<!-- skilllint-disable-next-line SL101 --> "
        "<!-- skilllint-disable-next-line SL103 -->\n"
        "See `scripts/a.py` and `scripts/gone.py`.\n"
    )
    kept, suppressed, findings = check(tmp_path, body, files={"scripts/a.py": "print()\n"})

    assert sorted(ids(findings)) == ["SL101", "SL103"]
    assert (kept, suppressed) == ([], 2)


def test_whole_file_comment_silences_the_folder_level_finding_on_line_one(tmp_path):
    body = "<!-- skilllint-disable SL104 -->\nNothing refers to the bundled file.\n"
    kept, suppressed, findings = check(tmp_path, body, files={"assets/unused.txt": "x"})

    assert [(f.rule_id, f.line) for f in findings] == [("SL104", 1)]
    assert (kept, suppressed) == ([], 1)


def test_crlf_file_applies_next_line_comments_to_the_right_line(tmp_path):
    body = "<!-- skilllint-disable-next-line SL101 -->\nSee `scripts/a.py`.\nSee `scripts/b.py`.\n"
    kept, suppressed, findings = check(tmp_path, body, newline="\r\n")

    assert [f.line for f in findings] == [6, 7]
    assert [f.line for f in kept] == [7]
    assert suppressed == 1


def test_next_line_comment_skips_lines_holding_only_unicode_whitespace(tmp_path):
    body = "<!-- skilllint-disable-next-line SL101 -->\n \n\u3000\nSee `scripts/a.py`.\n"
    kept, suppressed, _ = check(tmp_path, body)
    assert (kept, suppressed) == ([], 1)


def test_repeating_an_id_in_one_comment_counts_each_finding_once(tmp_path):
    body = "<!-- skilllint-disable SL101 SL101 sl101 -->\nSee `scripts/a.py` and `scripts/b.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)

    assert ids(findings) == ["SL101", "SL101"]
    assert (kept, suppressed) == ([], 2)


def test_many_directives_on_one_line_all_reach_the_text_after_a_long_blank_run(tmp_path):
    directives = "<!-- skilllint-disable-next-line SL101 --> " * 2000
    body = directives + "\n" + "\n" * 20000 + "See `scripts/a.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)

    assert ids(findings) == ["SL101"]
    assert (kept, suppressed) == ([], 1)
