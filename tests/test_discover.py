from pathlib import Path

import pytest

from skilllint.discover import discover_skill_files


def write(path: Path, text: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_finds_nested_skills_sorted(tmp_path):
    second = write(tmp_path / "b" / "SKILL.md")
    first = write(tmp_path / "a" / "deep" / "SKILL.md")
    write(tmp_path / "a" / "README.md")
    assert discover_skill_files([tmp_path]) == [first, second]


def test_skips_vendored_directories(tmp_path):
    kept = write(tmp_path / "skill" / "SKILL.md")
    for name in (".git", "node_modules", ".venv"):
        write(tmp_path / name / "inner" / "SKILL.md")
    assert discover_skill_files([tmp_path]) == [kept]


def test_accepts_skill_file_directly(tmp_path):
    skill = write(tmp_path / "one" / "SKILL.md")
    assert discover_skill_files([skill]) == [skill]


def test_overlapping_arguments_are_deduplicated(tmp_path):
    skill = write(tmp_path / "one" / "SKILL.md")
    assert discover_skill_files([tmp_path, skill.parent, skill]) == [skill]


def test_rejects_other_files(tmp_path):
    notes = write(tmp_path / "notes.md")
    with pytest.raises(ValueError, match="notes.md"):
        discover_skill_files([notes])


def test_missing_path_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="missing"):
        discover_skill_files([tmp_path / "missing"])


def test_empty_directory_has_no_skills(tmp_path):
    assert discover_skill_files([tmp_path]) == []
