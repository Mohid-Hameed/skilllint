import pytest

from skilllint.cli import main
from skilllint.rules import RULES, SET_RULES, all_rules


def test_rules_prints_one_line_per_rule_in_id_order(capsys):
    assert main(["rules"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == len(RULES) + len(SET_RULES)
    assert lines[0] == (
        "SL001 missing-frontmatter error No YAML frontmatter, or the closing --- is missing"
    )
    assert "SL204 trigger-overlap warning description overlaps with another skill's" in lines
    assert [line.split()[0] for line in lines] == sorted(line.split()[0] for line in lines)


def test_explain_prints_header_summary_rationale_and_fix(capsys):
    assert main(["explain", "SL204"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("SL204 trigger-overlap (warning)\n")
    assert "description overlaps with another skill's" in out
    assert "Why it matters:" in out
    assert "How to fix:" in out


def test_explain_accepts_a_lowercase_id(capsys):
    assert main(["explain", "sl003"]) == 0
    assert capsys.readouterr().out.startswith("SL003 missing-name (error)")


def test_explain_unknown_id_exits_two_and_names_it(capsys):
    assert main(["explain", "SL999"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "unknown rule SL999" in captured.err


def test_explain_without_an_id_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as raised:
        main(["explain"])
    assert raised.value.code == 2


def test_every_rule_has_slug_summary_rationale_and_fix():
    rules = all_rules()
    assert rules
    for registered in rules:
        assert registered.slug.strip(), registered.id
        assert registered.summary.strip(), registered.id
        assert registered.rationale.strip(), registered.id
        assert registered.fix.strip(), registered.id


def test_rule_ids_and_slugs_are_unique():
    rules = all_rules()
    assert len({registered.id for registered in rules}) == len(rules)
    assert len({registered.slug for registered in rules}) == len(rules)
    assert not RULES.keys() & SET_RULES.keys()
