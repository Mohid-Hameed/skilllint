from __future__ import annotations

import os

import pytest
from conftest import make_skill

from skilllint.cli import main

VALID_SKILL = "---\nname: good\ndescription: Does a thing.\n---\n"
runs_as_root = hasattr(os, "geteuid") and os.geteuid() == 0


def test_yaml_value_that_fails_to_construct_is_reported_not_raised(tmp_path, capsys):
    # PyYAML matches 2024-13-45 as a timestamp, then raises ValueError, not YAMLError.
    skill = make_skill(
        tmp_path, "good", "---\nname: good\ndescription: d\nreleased: 2024-13-45\n---\n"
    )
    exit_code = main(["check", str(skill)])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Traceback" not in captured.err
    assert "SKILL.md:2: error SL002" in captured.out


def test_nul_character_in_frontmatter_is_an_invalid_yaml_finding(tmp_path, capsys):
    skill = make_skill(tmp_path, "good", "---\nname: good\x00\ndescription: d\n---\n")
    assert main(["check", str(skill)]) == 1
    assert "SL002" in capsys.readouterr().out


@pytest.mark.skipif(runs_as_root, reason="root ignores file permissions")
def test_unreadable_skill_file_is_a_clear_error(tmp_path, capsys):
    skill = make_skill(tmp_path, "good", VALID_SKILL)
    skill.chmod(0)
    try:
        exit_code = main(["check", str(tmp_path)])
    finally:
        skill.chmod(0o644)
    captured = capsys.readouterr()
    assert exit_code == 2
    assert str(skill) in captured.err


def test_dangling_symlink_named_skill_md_is_a_clear_error(tmp_path, capsys):
    folder = tmp_path / "dead"
    folder.mkdir()
    (folder / "SKILL.md").symlink_to(tmp_path / "missing-target")
    assert main(["check", str(tmp_path)]) == 2
    assert "SKILL.md" in capsys.readouterr().err


@pytest.mark.skipif(runs_as_root, reason="root ignores directory permissions")
def test_unreadable_directory_is_not_reported_as_zero_skills(tmp_path, capsys):
    make_skill(tmp_path, "locked/inner", VALID_SKILL.replace("good", "inner"))
    locked = tmp_path / "locked"
    locked.chmod(0)
    try:
        exit_code = main(["check", str(tmp_path)])
    finally:
        locked.chmod(0o755)
    assert exit_code != 0
    assert "locked" in capsys.readouterr().err


def test_missing_path_stays_a_usage_error_with_exit_zero_and_prints_no_summary(tmp_path, capsys):
    skill = make_skill(tmp_path, "good", VALID_SKILL)
    assert main(["check", str(skill), str(tmp_path / "nope"), "--exit-zero"]) == 2
    captured = capsys.readouterr()
    assert "nope" in captured.err
    assert "Checked" not in captured.out


def test_file_that_is_not_skill_md_is_rejected_with_its_name(tmp_path, capsys):
    notes = tmp_path / "README.md"
    notes.write_text(VALID_SKILL, encoding="utf-8")
    assert main(["check", str(notes)]) == 2
    captured = capsys.readouterr()
    assert "README.md" in captured.err
    assert "Checked" not in captured.out


@pytest.mark.parametrize(
    "argv",
    [[], ["bogus"], ["check", "--no-such-flag"], ["check", "--format"]],
)
def test_bad_command_lines_exit_two_with_usage_message(argv, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(argv)
    assert exit_info.value.code == 2
    assert "usage:" in capsys.readouterr().err


def test_one_unreadable_skill_does_not_hide_findings_for_the_others(tmp_path, capsys):
    make_skill(tmp_path, "a-binary", "")
    (tmp_path / "a-binary" / "SKILL.md").write_bytes(b"\xff\xfe\x00bad")
    make_skill(tmp_path, "b-broken", "---\ndescription: d\n---\n")
    exit_code = main(["check", str(tmp_path)])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert "a-binary" in captured.err
    assert "SL003" in captured.out
    assert "Checked 1 skills" in captured.out
