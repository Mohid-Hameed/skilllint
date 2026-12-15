from __future__ import annotations

import os
from pathlib import Path

from conftest import make_skill

from skilllint.rules import run_rules
from skilllint.skill import parse_skill

FRONTMATTER = "---\nname: good\ndescription: Does a thing. Use when needed.\n---\n"


def messages_for(tmp_path: Path, body: str, rule_id: str, files: dict[str, str] | None = None):
    skill_path = make_skill(tmp_path, "good", FRONTMATTER + body, files)
    return [
        (finding.line, finding.message)
        for finding in run_rules([parse_skill(skill_path)])
        if finding.rule_id == rule_id
    ]


def test_sl101_reports_missing_script_with_its_line(tmp_path):
    body = "Run `python scripts/convert.py` now.\n"
    assert messages_for(tmp_path, body, "SL101") == [
        (5, "referenced file does not exist: scripts/convert.py")
    ]


def test_sl101_accepts_existing_files_of_every_kind(tmp_path):
    body = (
        "Run `python scripts/build.py`.\n"
        "See [guide](references/format.md).\n"
        "```\npython ./scripts/build.py\n```\n"
    )
    files = {"scripts/build.py": "x", "references/format.md": "x"}
    assert messages_for(tmp_path, body, "SL101", files) == []


def test_sl101_ignores_prefixes_that_are_not_in_the_folder(tmp_path):
    body = "Edit `src/app.py` and `/usr/bin/env`.\n"
    assert messages_for(tmp_path, body, "SL101") == []


def test_sl101_checks_top_level_folders_that_exist(tmp_path):
    body = "Open `data/input.csv`.\n"
    assert messages_for(tmp_path, body, "SL101", {"data/other.csv": "x"}) == [
        (5, "referenced file does not exist: data/input.csv")
    ]


def test_sl101_checks_top_level_files_that_exist(tmp_path):
    body = "Read `notes.md` and `missing/x.py`.\n"
    assert messages_for(tmp_path, body, "SL101", {"notes.md": "x"}) == []


def test_sl101_reports_missing_link_target_and_fenced_token(tmp_path):
    body = "[a](assets/logo.png)\n```sh\nbash scripts/run.sh\n```\n"
    assert messages_for(tmp_path, body, "SL101") == [
        (5, "referenced file does not exist: assets/logo.png"),
        (7, "referenced file does not exist: scripts/run.sh"),
    ]


def test_sl101_does_not_report_escaping_paths(tmp_path):
    assert messages_for(tmp_path, "[x](../shared/a.md)\n", "SL101") == []


def test_sl101_normalizes_dot_segments(tmp_path):
    body = "Run `scripts/../scripts/build.py`.\n"
    assert messages_for(tmp_path, body, "SL101", {"scripts/build.py": "x"}) == []


def test_sl102_reports_parent_and_absolute_link_targets(tmp_path):
    body = "[a](../shared/a.md)\n[b](/etc/hosts)\n[c](references/ok.md)\n[d](sub/../../x.md)\n"
    assert messages_for(tmp_path, body, "SL102", {"references/ok.md": "x"}) == [
        (5, "reference escapes the skill folder: ../shared/a.md"),
        (6, "reference escapes the skill folder: /etc/hosts"),
        (8, "reference escapes the skill folder: sub/../../x.md"),
    ]


def test_sl102_ignores_paths_in_code(tmp_path):
    body = "Run `cat ../notes.md` and `ls /tmp/out.txt`.\n"
    assert messages_for(tmp_path, body, "SL102") == []


def test_sl103_reports_script_without_exec_bit_or_shebang(tmp_path):
    body = "Run `python scripts/plain.py` and `bash scripts/plain.sh`.\n"
    files = {"scripts/plain.py": "print(1)\n", "scripts/plain.sh": "echo hi\n"}
    assert messages_for(tmp_path, body, "SL103", files) == [
        (5, "script is not executable and has no shebang: scripts/plain.py"),
        (5, "script is not executable and has no shebang: scripts/plain.sh"),
    ]


def test_sl103_accepts_shebang_or_exec_bit(tmp_path):
    body = "Run `scripts/a.py` and `scripts/b.sh`.\n"
    files = {"scripts/a.py": "#!/usr/bin/env python3\n", "scripts/b.sh": "echo hi\n"}
    skill_path = make_skill(tmp_path, "good", FRONTMATTER + body, files)
    os.chmod(skill_path.parent / "scripts/b.sh", 0o755)
    findings = run_rules([parse_skill(skill_path)])
    assert [f for f in findings if f.rule_id == "SL103"] == []


def test_sl103_flags_file_after_exec_bit_is_removed(tmp_path):
    skill_path = make_skill(
        tmp_path, "good", FRONTMATTER + "Run `scripts/b.sh`.\n", {"scripts/b.sh": "echo\n"}
    )
    script = skill_path.parent / "scripts/b.sh"
    os.chmod(script, 0o755)
    os.chmod(script, 0o644)
    findings = run_rules([parse_skill(skill_path)])
    assert [f.line for f in findings if f.rule_id == "SL103"] == [5]


def test_sl103_ignores_missing_and_non_script_files(tmp_path):
    body = "Run `scripts/missing.py`, read `references/a.md`, and `scripts/tool.js`.\n"
    files = {"references/a.md": "x", "scripts/tool.js": "x"}
    assert messages_for(tmp_path, body, "SL103", files) == []


def test_sl104_reports_unreferenced_bundled_files(tmp_path):
    body = "Run `python scripts/build.py`.\n"
    files = {
        "scripts/build.py": "#!/usr/bin/env python3\n",
        "assets/logo.txt": "x",
        "references/deep/notes.md": "x",
        "other/ignored.txt": "x",
    }
    assert messages_for(tmp_path, body, "SL104", files) == [
        (1, "bundled file is never referenced: references/deep/notes.md"),
        (1, "bundled file is never referenced: assets/logo.txt"),
    ]


def test_sl104_accepts_files_mentioned_anywhere_in_the_text(tmp_path):
    body = "Logo lives at assets/logo.txt for reports.\n"
    assert messages_for(tmp_path, body, "SL104", {"assets/logo.txt": "x"}) == []


def test_report_builder_sample_reports_missing_script_and_unused_asset():
    sample = Path(__file__).parent.parent / "samples/references/report-builder/SKILL.md"
    findings = [f for f in run_rules([parse_skill(sample)]) if f.rule_id.startswith("SL1")]
    assert [(f.rule_id, f.message) for f in findings] == [
        ("SL104", "bundled file is never referenced: assets/logo.txt"),
        ("SL101", "referenced file does not exist: scripts/convert.py"),
    ]


def test_sl101_reports_missing_link_targets_even_outside_known_folders(tmp_path):
    body = "See [g](guide.md) and [a](docs/api.md).\n"
    assert messages_for(tmp_path, body, "SL101") == [
        (5, "referenced file does not exist: guide.md"),
        (5, "referenced file does not exist: docs/api.md"),
    ]
