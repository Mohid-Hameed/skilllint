from __future__ import annotations

from conftest import make_skill

from skilllint.refs import Ref, extract_refs
from skilllint.skill import parse_skill

FRONTMATTER = "---\nname: good\ndescription: x\n---\n"


def refs_in(tmp_path, body: str) -> list[Ref]:
    return extract_refs(parse_skill(make_skill(tmp_path, "good", FRONTMATTER + body)))


def paths_in(tmp_path, body: str) -> list[str]:
    return [ref.path for ref in refs_in(tmp_path, body)]


def test_link_and_image_targets_are_extracted(tmp_path):
    body = "[guide](references/api.md) and ![logo](assets/logo.png)\n"
    assert refs_in(tmp_path, body) == [
        Ref("references/api.md", 5, "link"),
        Ref("assets/logo.png", 5, "link"),
    ]


def test_urls_mailto_and_page_anchors_are_ignored(tmp_path):
    body = (
        "[a](https://example.com/x.md) [b](http://example.com) "
        "[c](mailto:me@example.com) [d](#usage) [e](ftp://host/f.txt)\n"
    )
    assert refs_in(tmp_path, body) == []


def test_anchor_and_query_are_stripped_from_link_targets(tmp_path):
    body = (
        '[a](references/api.md#auth) [b](references/api.md?raw=1) [c](<references/b.md> "Title")\n'
    )
    assert paths_in(tmp_path, body) == ["references/api.md", "references/api.md", "references/b.md"]


def test_inline_code_paths_are_extracted(tmp_path):
    body = "Run `scripts/convert.py` or read `notes.md`, not `word` or `x = 1`.\n"
    assert refs_in(tmp_path, body) == [
        Ref("scripts/convert.py", 5, "code"),
        Ref("notes.md", 5, "code"),
    ]


def test_each_word_of_an_inline_command_is_tested(tmp_path):
    assert paths_in(tmp_path, "Use `python scripts/convert.py --force`.\n") == [
        "scripts/convert.py"
    ]


def test_globs_flags_and_placeholders_are_not_candidates(tmp_path):
    body = "`scripts/*.py` `--out/dir` `-x.py` `src/{a,b}.py` `<dir>/x.md` `$HOME/x.md` `a?.md`\n"
    assert refs_in(tmp_path, body) == []


def test_urls_in_code_are_not_candidates(tmp_path):
    assert refs_in(tmp_path, "`https://example.com/a/b.md` `//host/x.md`\n") == []


def test_fenced_command_tokens_are_split_on_whitespace(tmp_path):
    body = "```bash\npython scripts/convert.py --in data.csv -o out/\necho done\n```\n"
    assert refs_in(tmp_path, body) == [
        Ref("scripts/convert.py", 6, "fence"),
        Ref("data.csv", 6, "fence"),
        Ref("out/", 6, "fence"),
    ]


def test_quotes_and_trailing_punctuation_are_trimmed(tmp_path):
    body = "```\ncat \"references/a.md\", 'references/b.md';\n```\n"
    assert paths_in(tmp_path, body) == ["references/a.md", "references/b.md"]


def test_parent_directory_paths_keep_their_dots(tmp_path):
    assert paths_in(tmp_path, "See `../shared/x.md` and `./scripts/a.sh`.\n") == [
        "../shared/x.md",
        "./scripts/a.sh",
    ]


def test_fence_ends_at_matching_closer_only(tmp_path):
    body = "````\n```\nscripts/inside.py\n````\n`scripts/after.py`\n"
    assert refs_in(tmp_path, body) == [
        Ref("scripts/inside.py", 7, "fence"),
        Ref("scripts/after.py", 9, "code"),
    ]


def test_links_inside_fences_are_not_extracted(tmp_path):
    assert refs_in(tmp_path, "```\n[a](b/c.md)\n```\n") == []


def test_tilde_fences_are_recognised(tmp_path):
    assert refs_in(tmp_path, "~~~\nscripts/a.sh\n~~~\n") == [Ref("scripts/a.sh", 6, "fence")]


def test_line_numbers_are_absolute_file_lines(tmp_path):
    body = "intro\n\n[a](references/a.md)\ntext\n`scripts/b.py`\n"
    assert [(ref.path, ref.line) for ref in refs_in(tmp_path, body)] == [
        ("references/a.md", 7),
        ("scripts/b.py", 9),
    ]


def test_file_without_frontmatter_counts_from_line_one(tmp_path):
    skill = parse_skill(make_skill(tmp_path, "bare", "# Title\n`scripts/a.py`\n"))
    assert extract_refs(skill) == [Ref("scripts/a.py", 2, "code")]
