from __future__ import annotations

import unicodedata

from conftest import findings_for, make_skill

from skilllint.rules import run_rules
from skilllint.rules.trigger import tokenize
from skilllint.skill import parse_skill


def overlap_findings(tmp_path, descriptions):
    skills = [
        parse_skill(
            make_skill(tmp_path, folder, f"---\nname: {folder}\ndescription: {text}\n---\n# X\n")
        )
        for folder, text in descriptions.items()
    ]
    return [f for f in run_rules(skills) if f.rule_id == "SL204"]


def overlap_pairs(findings):
    return sorted((f.path.parent.name, f.message) for f in findings)


def test_sl202_phrase_still_matches_when_whitespace_between_its_words_varies(tmp_path):
    double_space = "description: Reads PDF files and helps  with forms. Use when asked to fill."
    line_break = "description: |\n  Reads PDF files and helps\n  with forms. Use when asked."
    for description_lines in (double_space, line_break):
        findings = findings_for(tmp_path, f"---\nname: good\n{description_lines}\n---\n# Good\n")
        assert [f.message for f in findings if f.rule_id == "SL202"] == [
            "description uses vague wording: 'helps with'"
        ], description_lines


def test_description_line_is_found_when_frontmatter_is_a_flow_mapping(tmp_path):
    findings = findings_for(tmp_path, "---\n{name: good, description: Short}\n---\n# Good\n")
    assert [(f.rule_id, f.line) for f in findings if f.rule_id == "SL201"] == [("SL201", 2)]


def test_tokenize_keeps_accented_words_whole_and_splits_on_digits_and_underscores():
    assert tokenize("ab abc snake_case mp3 Résumé Zürich") == {
        "abc",
        "snake",
        "case",
        "résumé",
        "zürich",
    }


def test_sl204_sees_the_same_text_in_composed_and_decomposed_unicode_as_identical(tmp_path):
    description = (
        "Extraer texto y tablas de documentos, además de convertir información "
        "y extracción rápida. Use when asked."
    )
    findings = overlap_findings(
        tmp_path,
        {
            "a-composed": unicodedata.normalize("NFC", description),
            "b-decomposed": unicodedata.normalize("NFD", description),
        },
    )
    assert overlap_pairs(findings) == [
        ("b-decomposed", "description overlaps with skill 'a-composed' (similarity 1.00)")
    ]


def test_sl204_threshold_is_inclusive_at_exactly_half(tmp_path):
    at_threshold = overlap_findings(
        tmp_path / "at", {"one": "alpha beta gamma", "two": "alpha beta delta"}
    )
    below_threshold = overlap_findings(
        tmp_path / "below", {"one": "alpha beta gamma", "two": "alpha beta delta epsilon"}
    )
    assert overlap_pairs(at_threshold) == [
        ("two", "description overlaps with skill 'one' (similarity 0.50)")
    ]
    assert below_threshold == []


def test_sl204_three_identical_descriptions_report_each_pair_once_whatever_the_input_order(
    tmp_path,
):
    description = "Extract text and tables from PDF files and merge them"
    findings = overlap_findings(
        tmp_path, {"c-skill": description, "a-skill": description, "b-skill": description}
    )
    assert overlap_pairs(findings) == [
        ("b-skill", "description overlaps with skill 'a-skill' (similarity 1.00)"),
        ("c-skill", "description overlaps with skill 'a-skill' (similarity 1.00)"),
        ("c-skill", "description overlaps with skill 'b-skill' (similarity 1.00)"),
    ]


def test_sl204_lands_on_the_skill_that_comes_later_in_the_printed_order(tmp_path):
    # "pdf-helper/SKILL.md" prints before "pdf/SKILL.md" because '-' sorts before '/'.
    description = "Extract text and tables from PDF files and merge them"
    findings = overlap_findings(tmp_path, {"pdf-helper": description, "pdf": description})
    assert overlap_pairs(findings) == [
        ("pdf", "description overlaps with skill 'pdf-helper' (similarity 1.00)")
    ]


def test_very_long_description_is_still_checked_to_the_last_word(tmp_path):
    description = "pdf " * 50_000 + "etc"
    findings = findings_for(tmp_path, f"---\nname: good\ndescription: {description}\n---\n# Good\n")
    assert [(f.rule_id, f.line) for f in findings if f.rule_id.startswith("SL2")] == [
        ("SL202", 3),
        ("SL203", 3),
    ]
