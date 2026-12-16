from __future__ import annotations

from conftest import findings_for, make_skill

from skilllint.rules import run_rules
from skilllint.rules.trigger import jaccard, tokenize
from skilllint.skill import parse_skill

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


def test_sl203_requires_whole_words(tmp_path):
    for text in ("Runs because when files change", "Fixes an excuse for delays in reports"):
        assert len(messages_for(tmp_path, f"description: {text}", "SL203")) == 1, text


def test_trigger_rules_stay_quiet_when_description_is_missing_or_not_text(tmp_path):
    for description in ("description:", "description: 42", "other: value"):
        findings = findings_for(tmp_path, skill_text(description), folder="good")
        assert [f for f in findings if f.rule_id.startswith("SL2")] == [], description


def test_tokenize_lowercases_and_drops_short_words_and_stopwords():
    assert tokenize("Use the PDF to Extract Text, 42 of it!") == {"pdf", "extract", "text"}


def test_jaccard_of_fixed_descriptions():
    first = tokenize("Extract text from PDF files")
    second = tokenize("Extract text from PDF documents")
    assert first == {"extract", "text", "pdf", "files"}
    assert jaccard(first, second) == 0.6


def test_jaccard_of_disjoint_and_empty_sets_is_zero():
    assert jaccard(tokenize("alpha beta"), tokenize("gamma delta")) == 0.0
    assert jaccard(frozenset(), frozenset()) == 0.0


def overlap_findings(tmp_path, descriptions):
    skills = [
        parse_skill(
            make_skill(tmp_path, folder, f"---\nname: {folder}\ndescription: {text}\n---\n# X\n")
        )
        for folder, text in descriptions.items()
    ]
    return [f for f in run_rules(skills) if f.rule_id == "SL204"]


def test_sl204_reports_only_the_colliding_pair_once_on_the_later_path(tmp_path):
    findings = overlap_findings(
        tmp_path,
        {
            "pdf-tools": "Extract text and tables from PDF files. Use when the user reads PDF.",
            "pdf-helper": "Extract text and tables from PDF documents. Use when user reads PDF.",
            "calendar": "Schedule meetings and send invitations. Use when the user books rooms.",
        },
    )
    assert [(f.path.parent.name, f.line, f.severity.value, f.message) for f in findings] == [
        (
            "pdf-tools",
            3,
            "warning",
            "description overlaps with skill 'pdf-helper' (similarity 0.71)",
        )
    ]


def test_sl204_ignores_skills_without_a_usable_description(tmp_path):
    assert overlap_findings(tmp_path, {"one": "''", "two": "''"}) == []


def test_sl204_names_the_other_skill_by_path_when_folder_names_repeat(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    text = "Extract text and tables from PDF files. Use when the user reads PDF."
    skills = [
        parse_skill(make_skill(tmp_path, folder, f"---\nname: x\ndescription: {text}\n---\n"))
        for folder in ("team-a/pdf", "team-b/pdf", "other/unique")
    ]
    messages = [f.message for f in run_rules(skills) if f.rule_id == "SL204"]
    assert messages == [
        "description overlaps with skill 'unique' (similarity 1.00)",
        "description overlaps with skill 'unique' (similarity 1.00)",
        "description overlaps with skill 'team-a/pdf' (similarity 1.00)",
    ]
