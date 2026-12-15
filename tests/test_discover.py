from pathlib import Path

import pytest

from skilllint.discover import discover_skill_files
from skilllint.findings import Finding, Severity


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


def test_severity_ordering():
    assert Severity.ERROR > Severity.WARNING > Severity.INFO
    assert Severity.WARNING >= Severity.WARNING
    assert Severity.INFO <= Severity.WARNING
    assert sorted([Severity.INFO, Severity.ERROR, Severity.WARNING]) == [
        Severity.INFO,
        Severity.WARNING,
        Severity.ERROR,
    ]


def test_findings_sort_by_path_line_rule():
    def make(path: str, line: int, rule_id: str) -> Finding:
        return Finding(rule_id, Severity.INFO, Path(path), line, "m")

    findings = [make("b", 1, "SL001"), make("a", 5, "SL002"), make("a", 5, "SL001")]
    ordered = sorted(findings, key=lambda finding: finding.sort_key)
    assert [(f.path.name, f.line, f.rule_id) for f in ordered] == [
        ("a", 5, "SL001"),
        ("a", 5, "SL002"),
        ("b", 1, "SL001"),
    ]
