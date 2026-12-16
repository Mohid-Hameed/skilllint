from __future__ import annotations

import pytest
from conftest import GOOD_DESCRIPTION, make_skill

from skilllint.findings import Finding
from skilllint.rules import run_rules
from skilllint.skill import parse_skill
from skilllint.suppress import apply_suppressions

HEADER = f"---\nname: good\ndescription: {GOOD_DESCRIPTION}\n---\n"


def check(tmp_path, body: str) -> tuple[list[Finding], int, list[Finding]]:
    skill = parse_skill(make_skill(tmp_path, "good", HEADER + body))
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
    assert "SL101" in ids(findings)
    assert "SL101" not in ids(kept)
    assert suppressed >= 1


def test_disable_comment_leaves_other_rules_alone(tmp_path):
    body = "<!-- skilllint-disable SL999 -->\nSee `scripts/missing.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)
    assert (kept, suppressed) == (findings, 0)


def test_disable_without_ids_silences_every_rule(tmp_path):
    kept, suppressed, findings = check(
        tmp_path, "<!-- skilllint-disable -->\nSee `scripts/missing.py` and `assets/gone.txt`.\n"
    )
    assert findings
    assert kept == []
    assert suppressed == len(findings)


def test_disable_can_come_after_the_finding(tmp_path):
    body = "See `scripts/missing.py`.\n\n<!-- skilllint-disable SL101 -->\n"
    kept, suppressed, _ = check(tmp_path, body)
    assert "SL101" not in ids(kept)
    assert suppressed == 1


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
    assert "SL101" not in ids(kept)
    assert suppressed == 1


def test_next_line_comment_only_silences_listed_rules(tmp_path):
    body = "<!-- skilllint-disable-next-line SL104 -->\nSee `scripts/one.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)
    assert (kept, suppressed) == (findings, 0)


def test_next_line_without_ids_silences_every_rule_on_that_line(tmp_path):
    body = "<!-- skilllint-disable-next-line -->\nSee `scripts/one.py` and `scripts/two.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)
    assert kept == []
    assert suppressed == len(findings) == 2


def test_next_line_comment_at_end_of_file_silences_nothing(tmp_path):
    kept, suppressed, findings = check(
        tmp_path, "See `scripts/one.py`.\n<!-- skilllint-disable-next-line SL101 -->\n"
    )
    assert (kept, suppressed) == (findings, 0)


def test_rule_ids_in_comments_are_case_insensitive(tmp_path):
    kept, suppressed, _ = check(tmp_path, "<!-- skilllint-disable sl101 -->\nSee `scripts/x.py`.\n")
    assert "SL101" not in ids(kept)
    assert suppressed == 1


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
    assert {f.path for f in kept} == {loud.path}
    assert suppressed == len(findings) - len(kept) > 0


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
    assert "SL101" not in ids(kept)
    assert suppressed == 1


def test_malformed_comment_is_ignored(tmp_path):
    body = "<!-- skilllint-disable SL101, SL103 -->\nSee `scripts/missing.py`.\n"
    kept, suppressed, findings = check(tmp_path, body)
    assert (kept, suppressed) == (findings, 0)
