from __future__ import annotations

import os

import pytest
from conftest import make_skill

from skilllint.cli import main

FRONTMATTER = "---\nname: good\ndescription: Does a thing. Use when needed.\n---\n"
runs_as_root = hasattr(os, "geteuid") and os.geteuid() == 0
needs_permissions = pytest.mark.skipif(runs_as_root, reason="root ignores file permissions")


def check_without_crashing(path, capsys):
    """Run the CLI; an uncaught exception fails the test with its own traceback."""
    exit_code = main(["check", str(path)])
    captured = capsys.readouterr()
    assert "Traceback" not in captured.err
    return exit_code, captured


@needs_permissions
def test_referenced_script_that_cannot_be_read_does_not_crash(tmp_path, capsys):
    skill = make_skill(
        tmp_path,
        "good",
        FRONTMATTER + "Run `python scripts/run.py`.\n",
        {"scripts/run.py": "print(1)\n"},
    )
    script = tmp_path / "good" / "scripts" / "run.py"
    script.chmod(0)
    try:
        exit_code, captured = check_without_crashing(skill, capsys)
    finally:
        script.chmod(0o644)
    assert exit_code == 2 or "SL103" in captured.out
    assert exit_code == 2 or str(script.name) in captured.out


@needs_permissions
def test_reference_into_an_unreadable_bundled_folder_does_not_crash(tmp_path, capsys):
    skill = make_skill(
        tmp_path,
        "good",
        FRONTMATTER + "Run `python scripts/run.py`.\n",
        {"scripts/run.py": "#!/usr/bin/env python3\n"},
    )
    scripts = tmp_path / "good" / "scripts"
    scripts.chmod(0)
    try:
        exit_code, captured = check_without_crashing(skill, capsys)
    finally:
        scripts.chmod(0o755)
    assert exit_code != 0
    assert "scripts" in captured.err or "SL101" in captured.out


@needs_permissions
def test_skill_folder_that_cannot_be_listed_does_not_crash(tmp_path, capsys):
    skill = make_skill(tmp_path, "good", FRONTMATTER + "Run `python scripts/run.py`.\n")
    folder = skill.parent
    folder.chmod(0o311)
    try:
        exit_code, captured = check_without_crashing(skill, capsys)
    finally:
        folder.chmod(0o755)
    assert exit_code != 0
    assert "good" in captured.err or "SL1" in captured.out


def test_nul_character_in_a_referenced_path_is_just_a_missing_file(tmp_path, capsys):
    body = "Run `scripts/a\x00b.py`.\n[doc](references/a\x00b.md)\n"
    skill = make_skill(tmp_path, "good", FRONTMATTER + body, {"scripts/real.py": "#!/bin/sh\n"})
    exit_code, captured = check_without_crashing(skill, capsys)
    assert exit_code == 1
    assert "SL101 referenced file does not exist: references/a\x00b.md" in captured.out


def test_symlink_loop_in_bundled_files_neither_hangs_nor_crashes(tmp_path, capsys):
    skill = make_skill(
        tmp_path,
        "good",
        FRONTMATTER + "Run `scripts/loop/run.py` and read [x](references/loop).\n",
    )
    for name in ("scripts", "references"):
        (skill.parent / name).mkdir()
        (skill.parent / name / "loop").symlink_to("loop")
    (skill.parent / "references" / "cycle").symlink_to("..")
    exit_code, captured = check_without_crashing(skill, capsys)
    assert exit_code in (0, 1)
    assert "Checked 1 skill" in captured.out


def test_bundled_folder_that_is_a_plain_file_is_reported_not_crashed_on(tmp_path, capsys):
    skill = make_skill(
        tmp_path,
        "good",
        FRONTMATTER + "Run `scripts/run.py`.\n",
        {"scripts": "not a folder\n"},
    )
    exit_code, captured = check_without_crashing(skill, capsys)
    assert exit_code == 1
    assert "SL101 referenced file does not exist: scripts/run.py" in captured.out


def test_checking_a_bare_skill_md_from_inside_its_folder_still_finds_bundled_files(
    tmp_path, monkeypatch, capsys
):
    make_skill(
        tmp_path,
        "good",
        FRONTMATTER + "Run `python scripts/convert.py`.\n",
        {"assets/logo.txt": "x\n"},
    )
    monkeypatch.chdir(tmp_path / "good")
    exit_code = main(["check", "SKILL.md"])
    out = capsys.readouterr().out
    assert exit_code == 1
    assert "SL101 referenced file does not exist: scripts/convert.py" in out
    assert "SL104 bundled file is never referenced: assets/logo.txt" in out
