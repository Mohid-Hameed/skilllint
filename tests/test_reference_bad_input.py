from __future__ import annotations

import errno
import os

import pytest
from conftest import make_skill

from skilllint.cli import main
from skilllint.findings import Severity
from skilllint.rules import RULES, Rule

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
    assert exit_code == 2
    assert captured.err.startswith("skilllint: cannot check ")
    assert captured.err.strip().endswith("scripts/run.py: Permission denied")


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
    assert exit_code == 2
    assert captured.err.strip().endswith("scripts/run.py: Permission denied")
    assert "SL101" not in captured.out


@needs_permissions
def test_skill_folder_that_cannot_be_listed_does_not_crash(tmp_path, capsys):
    skill = make_skill(tmp_path, "good", FRONTMATTER + "Run `python scripts/run.py`.\n")
    folder = skill.parent
    folder.chmod(0o311)
    try:
        exit_code, captured = check_without_crashing(skill, capsys)
    finally:
        folder.chmod(0o755)
    assert exit_code == 2
    assert captured.err.strip().endswith("good: Permission denied")
    assert "SL101" not in captured.out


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


@needs_permissions
def test_unreadable_script_in_one_skill_keeps_findings_of_the_others(tmp_path, capsys):
    make_skill(
        tmp_path,
        "a-locked",
        FRONTMATTER.replace("good", "a-locked") + "Run `python scripts/run.py`.\n",
        {"scripts/run.py": "print(1)\n"},
    )
    make_skill(
        tmp_path,
        "b-open",
        FRONTMATTER.replace("good", "b-open") + "Run `python scripts/gone.py`.\n",
    )
    script = tmp_path / "a-locked" / "scripts" / "run.py"
    script.chmod(0)
    try:
        exit_code, captured = check_without_crashing(tmp_path, capsys)
    finally:
        script.chmod(0o644)
    assert exit_code == 2
    assert "SL101 referenced file does not exist: scripts/gone.py" in captured.out
    assert "Checked 2 skills" in captured.out
    assert captured.err.strip().endswith("scripts/run.py: Permission denied")


def test_error_without_a_filename_names_the_skill_file(tmp_path, capsys, monkeypatch):
    skill = make_skill(tmp_path, "good", FRONTMATTER)

    def fail(skill):
        raise OSError(errno.EIO, "Input/output error")
        yield

    failing_rule = Rule(
        "SL999", "always-fails", Severity.ERROR, "Always fails", "Test only.", "None.", fail
    )
    monkeypatch.setitem(RULES, "SL999", failing_rule)
    exit_code, captured = check_without_crashing(skill, capsys)
    assert exit_code == 2
    assert captured.err.strip().endswith("SKILL.md: Input/output error")
    assert "None" not in captured.err


@needs_permissions
def test_unreadable_script_keeps_the_frontmatter_findings_of_the_same_skill(tmp_path, capsys):
    skill = make_skill(
        tmp_path,
        "locked",
        "---\nname: Wrong\ndescription: d\n---\nRun `scripts/run.py`.\n",
        {"scripts/run.py": "print(1)\n"},
    )
    script = tmp_path / "locked" / "scripts" / "run.py"
    script.chmod(0)
    try:
        exit_code, captured = check_without_crashing(skill, capsys)
    finally:
        script.chmod(0o644)
    assert exit_code == 2
    assert "SL005" in captured.out
