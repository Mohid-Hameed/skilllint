from __future__ import annotations

import time
from pathlib import Path

from conftest import make_skill

from skilllint.refs import extract_refs
from skilllint.rules import run_rules
from skilllint.skill import parse_skill

FRONTMATTER = "---\nname: good\ndescription: Does a thing. Use when needed.\n---\n"


def reference_findings(tmp_path: Path, body: str, files: dict[str, str] | None = None):
    skill_path = make_skill(tmp_path, "good", FRONTMATTER + body, files)
    return [
        (finding.rule_id, finding.line, finding.message)
        for finding in run_rules([parse_skill(skill_path)])
        if finding.rule_id.startswith("SL1") and finding.rule_id != "SL104"
    ]


def test_path_component_longer_than_the_filesystem_limit_is_just_missing(tmp_path):
    name = "a" * 300
    assert reference_findings(tmp_path, f"Run `scripts/{name}.py`.\n") == [
        ("SL101", 5, f"referenced file does not exist: scripts/{name}.py")
    ]


def test_same_missing_path_named_twice_on_one_line_is_reported_once(tmp_path):
    body = "See [`scripts/gone.py`](scripts/gone.py).\n"
    assert reference_findings(tmp_path, body) == [
        ("SL101", 5, "referenced file does not exist: scripts/gone.py")
    ]


def test_code_span_and_link_to_the_same_missing_file_on_one_line_are_reported_once(tmp_path):
    body = "Run `scripts/gone.py` ([gone](scripts/gone.py)).\n"
    assert reference_findings(tmp_path, body) == [
        ("SL101", 5, "referenced file does not exist: scripts/gone.py")
    ]


def test_link_to_a_missing_file_outside_conventional_folders_is_kept_beside_a_code_span(tmp_path):
    body = "Use `docs/gone.md` ([gone](docs/gone.md)).\n"
    assert reference_findings(tmp_path, body) == [
        ("SL101", 5, "referenced file does not exist: docs/gone.md")
    ]


def test_link_wrapping_an_image_yields_both_targets(tmp_path):
    body = "[![logo](assets/logo.png)](references/gone.md)\n"
    skill_path = make_skill(tmp_path, "good", FRONTMATTER + body, {"assets/logo.png": "x"})
    targets = [ref.path for ref in extract_refs(parse_skill(skill_path))]
    assert targets == ["assets/logo.png", "references/gone.md"]


def test_triple_backtick_span_on_one_line_does_not_open_a_fence(tmp_path):
    body = "Run ```scripts/gone.py``` first.\nThen read [guide](references/gone.md).\n"
    assert reference_findings(tmp_path, body) == [
        ("SL101", 5, "referenced file does not exist: scripts/gone.py"),
        ("SL101", 6, "referenced file does not exist: references/gone.md"),
    ]


def test_fence_nested_in_a_list_item_is_scanned(tmp_path):
    body = "- Convert:\n    ```bash\n    python scripts/gone.py\n    ```\n"
    assert reference_findings(tmp_path, body) == [
        ("SL101", 7, "referenced file does not exist: scripts/gone.py")
    ]


def test_existing_file_with_a_space_in_its_name_is_not_reported_missing(tmp_path):
    body = 'Run `python "scripts/my tool.py"`.\n'
    files = {"scripts/my tool.py": "#!/usr/bin/env python3\n"}
    assert reference_findings(tmp_path, body, files) == []


def test_missing_quoted_path_with_a_space_is_reported(tmp_path):
    body = 'Run `python "scripts/lost tool.py"`.\n'
    assert reference_findings(tmp_path, body) == [
        ("SL101", 5, "referenced file does not exist: scripts/lost tool.py")
    ]


def test_quoted_script_with_a_space_and_no_shebang_gets_sl103(tmp_path):
    body = "```\npython 'scripts/my tool.py'\n```\n"
    findings = reference_findings(tmp_path, body, {"scripts/my tool.py": "print(1)\n"})
    assert [(rule_id, message) for rule_id, _, message in findings] == [
        ("SL103", "script is not executable and has no shebang: scripts/my tool.py")
    ]


def test_unicode_paths_resolve_and_report_with_their_own_text(tmp_path):
    body = "Read `references/résumé.md` and `references/日本語.md`.\n"
    assert reference_findings(tmp_path, body, {"references/résumé.md": "x"}) == [
        ("SL101", 5, "referenced file does not exist: references/日本語.md")
    ]


def test_very_long_line_of_unclosed_brackets_is_scanned_in_reasonable_time(tmp_path):
    body = "[a](" * 20000 + "\n" + "Run `scripts/gone.py`.\n"
    skill_path = make_skill(tmp_path, "good", FRONTMATTER + body)
    skill = parse_skill(skill_path)
    started = time.monotonic()
    paths = [ref.path for ref in extract_refs(skill)]
    assert time.monotonic() - started < 5
    assert paths == ["scripts/gone.py"]
