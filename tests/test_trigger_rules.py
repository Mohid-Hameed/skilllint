from __future__ import annotations

from conftest import findings_for

GOOD_DESCRIPTION = "Extract text and tables from PDF files. Use when the user asks to read a PDF."


def skill_text(description_lines: str) -> str:
    return f"---\nname: good\n{description_lines}\n---\n# Good\n"


def messages_for(tmp_path, description_lines, rule_id):
    findings = findings_for(tmp_path, skill_text(description_lines))
    return [(f.line, f.severity.value, f.message) for f in findings if f.rule_id == rule_id]


def test_good_description_triggers_no_trigger_rules(tmp_path):
    findings = findings_for(tmp_path, skill_text(f"description: {GOOD_DESCRIPTION}"))
    assert [f for f in findings if f.rule_id.startswith("SL2")] == []


def test_sl201_short_description(tmp_path):
    assert messages_for(tmp_path, "description: Reads PDF files", "SL201") == [
        (3, "warning", "description is too short to trigger reliably (3 words, want at least 8)")
    ]


def test_sl201_eight_words_is_enough(tmp_path):
    description = "description: one two three four five six seven eight"
    assert messages_for(tmp_path, description, "SL201") == []


def test_sl201_counts_words_of_a_folded_description_and_points_at_its_key(tmp_path):
    assert messages_for(tmp_path, "description: >\n  Reads PDF\n  files", "SL201") == [
        (3, "warning", "description is too short to trigger reliably (3 words, want at least 8)")
    ]


def test_sl202_vague_wording_reports_first_hit_in_lowercase(tmp_path):
    description = "description: Helps With various PDF things when the user asks for them"
    assert messages_for(tmp_path, description, "SL202") == [
        (3, "warning", "description uses vague wording: 'helps with'")
    ]


def test_sl202_matches_whole_words_only(tmp_path):
    description = f"description: {GOOD_DESCRIPTION} Talks to etcd and anything miscellaneous."
    assert messages_for(tmp_path, description, "SL202") == []


def test_sl203_missing_trigger_clause(tmp_path):
    description = "description: Extracts text and tables from PDF files into Markdown output"
    assert messages_for(tmp_path, description, "SL203") == [
        (3, "info", "description has no trigger clause such as 'Use when ...'")
    ]


def test_sl203_accepts_clause_across_a_line_fold(tmp_path):
    description = (
        "description: >\n  Extracts text from PDF files.\n  Use\n  when converting reports."
    )
    assert messages_for(tmp_path, description, "SL203") == []


def test_trigger_rules_stay_quiet_when_description_is_missing_or_not_text(tmp_path):
    for description in ("description:", "description: 42", "other: value"):
        findings = findings_for(tmp_path, skill_text(description), folder="good")
        assert [f for f in findings if f.rule_id.startswith("SL2")] == [], description
