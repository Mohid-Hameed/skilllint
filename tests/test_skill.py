from __future__ import annotations

from conftest import make_skill

from skilllint.skill import parse_skill

VALID = """---
name: pdf-tools
description: Extract text from PDFs.
---
# PDF tools

Run it.
"""


def test_valid_frontmatter_and_body_line_numbers(tmp_path):
    skill = parse_skill(make_skill(tmp_path, "pdf-tools", VALID))

    assert skill.frontmatter == {"name": "pdf-tools", "description": "Extract text from PDFs."}
    assert skill.frontmatter_end_line == 4
    assert skill.parse_error is None
    assert skill.body_lines == ((5, "# PDF tools"), (6, ""), (7, "Run it."))
    assert skill.folder == tmp_path / "pdf-tools"
    assert skill.has_frontmatter


def test_missing_frontmatter_keeps_whole_file_as_body(tmp_path):
    skill = parse_skill(make_skill(tmp_path, "plain", "# Title\nText\n"))

    assert not skill.has_frontmatter
    assert skill.frontmatter == {}
    assert skill.parse_error is None
    assert skill.body_lines == ((1, "# Title"), (2, "Text"))


def test_unclosed_frontmatter_counts_as_missing(tmp_path):
    skill = parse_skill(make_skill(tmp_path, "open", "---\nname: x\n"))

    assert skill.frontmatter_end_line is None
    assert skill.frontmatter == {}


def test_fence_must_be_first_line(tmp_path):
    skill = parse_skill(make_skill(tmp_path, "late", "\n---\nname: x\n---\n"))

    assert skill.frontmatter_end_line is None


def test_bom_before_fence_is_ignored(tmp_path):
    path = make_skill(tmp_path, "bom", "")
    path.write_bytes(b"\xef\xbb\xbf" + VALID.encode())

    assert parse_skill(path).frontmatter["name"] == "pdf-tools"


def test_invalid_yaml_reports_problem_and_file_line(tmp_path):
    text = "---\nname: ok\ndescription: [unclosed\n---\nbody\n"
    skill = parse_skill(make_skill(tmp_path, "broken", text))

    assert skill.frontmatter == {}
    assert skill.frontmatter_end_line == 4
    assert skill.parse_error is not None
    assert skill.parse_error.line >= 3
    assert skill.parse_error.message
    assert skill.body_lines == ((5, "body"),)


def test_yaml_error_on_first_frontmatter_line_maps_to_line_two(tmp_path):
    skill = parse_skill(make_skill(tmp_path, "tab", "---\n\tname: x\n---\n"))

    assert skill.parse_error is not None
    assert skill.parse_error.line == 2


def test_non_mapping_frontmatter_is_an_error(tmp_path):
    skill = parse_skill(make_skill(tmp_path, "list", "---\n- a\n- b\n---\n"))

    assert skill.frontmatter == {}
    assert skill.parse_error is not None
    assert skill.parse_error.line == 2


def test_empty_frontmatter_is_an_empty_mapping(tmp_path):
    skill = parse_skill(make_skill(tmp_path, "empty", "---\n---\nbody\n"))

    assert skill.frontmatter == {}
    assert skill.parse_error is None
    assert skill.frontmatter_end_line == 2


def test_key_lines_point_at_top_level_keys_including_quoted_ones(tmp_path):
    text = '---\ndescription: |\n  name: not a key\n"name": x\nmetadata:\n  name: nested\n---\n'
    skill = parse_skill(make_skill(tmp_path, "keys", text))

    assert skill.key_lines == {"description": 2, "name": 4, "metadata": 5}
