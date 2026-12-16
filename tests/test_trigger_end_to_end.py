"""Trigger-quality rules through the command line, next to the frontmatter and reference rules."""

from __future__ import annotations

import shutil
import subprocess

import pytest
from conftest import ROOMS_DESCRIPTION, make_skill
from test_end_to_end import REPO_ROOT, run_skilllint

PDF_DESCRIPTION = (
    "Extract text and tables from PDF files, merge or split PDFs, and fill PDF forms. "
    "Use when the user asks to work with .pdf documents."
)


def skill_text(name: str, description: str, body: str = "# Body\n") -> str:
    return f"---\nname: {name}\ndescription: {description}\n---\n\n{body}"


def test_git_checkout_reports_trigger_reference_and_frontmatter_findings_together(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    make_skill(
        tmp_path,
        ".claude/skills/pdf-tools",
        skill_text("pdf-tools", PDF_DESCRIPTION, "Run `python scripts/extract.py`.\n"),
        {"scripts/extract.py": "#!/usr/bin/env python3\n"},
    )
    (tmp_path / ".claude/skills/pdf-tools/scripts/extract.py").chmod(0o755)
    make_skill(
        tmp_path,
        ".claude/skills/pdf-helper",
        skill_text("pdf-helper", PDF_DESCRIPTION, "Run `python scripts/missing.py`.\n"),
    )
    make_skill(tmp_path, "skills/notes", skill_text("notes", "Helps with notes etc."))
    make_skill(tmp_path, "skills/rooms", skill_text("rooms", ROOMS_DESCRIPTION))
    make_skill(tmp_path, "skills/Wrong", skill_text("wrong", ROOMS_DESCRIPTION + " Also reminds."))
    make_skill(tmp_path, "node_modules/vendored/dup", skill_text("dup", PDF_DESCRIPTION))
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)

    completed = run_skilllint(tmp_path)

    assert completed.stderr == ""
    assert completed.returncode == 1
    assert completed.stdout.splitlines() == [
        ".claude/skills/pdf-helper/SKILL.md:6: error SL101 "
        "referenced file does not exist: scripts/missing.py",
        ".claude/skills/pdf-tools/SKILL.md:3: warning SL204 "
        "description overlaps with skill 'pdf-helper' (similarity 1.00)",
        "skills/Wrong/SKILL.md:2: warning SL006 name 'wrong' does not match folder name 'Wrong'",
        "skills/notes/SKILL.md:3: warning SL201 "
        "description is too short to trigger reliably (4 words, want at least 8)",
        "skills/notes/SKILL.md:3: warning SL202 description uses vague wording: 'helps with'",
        "skills/notes/SKILL.md:3: info SL203 "
        "description has no trigger clause such as 'Use when ...'",
        "skills/rooms/SKILL.md:3: warning SL204 "
        "description overlaps with skill 'Wrong' (similarity 0.88)",
        "Checked 5 skills: 1 errors, 5 warnings, 0 suppressed",
    ]


def test_warnings_and_info_from_trigger_rules_do_not_fail_the_run(tmp_path):
    make_skill(tmp_path, "notes", skill_text("notes", "Helps with notes etc."))
    make_skill(tmp_path, "notes-two", skill_text("notes-two", "Helps with notes etc."))

    completed = run_skilllint(tmp_path)

    assert completed.returncode == 0
    assert "SL204" in completed.stdout
    assert "SL203" in completed.stdout


def test_overlap_is_found_between_skills_given_as_separate_path_arguments(tmp_path):
    make_skill(tmp_path, "team-a/pdf-tools", skill_text("pdf-tools", PDF_DESCRIPTION))
    make_skill(tmp_path, "team-b/pdf-helper", skill_text("pdf-helper", PDF_DESCRIPTION))
    make_skill(tmp_path, "team-b/rooms", skill_text("rooms", ROOMS_DESCRIPTION))

    completed = run_skilllint(tmp_path, "team-b", "team-a")

    assert completed.stdout.splitlines() == [
        "team-b/pdf-helper/SKILL.md:3: warning SL204 "
        "description overlaps with skill 'pdf-tools' (similarity 1.00)",
        "Checked 3 skills: 0 errors, 1 warnings, 0 suppressed",
    ]


def test_overlap_line_follows_a_folded_description_key(tmp_path):
    folded = f"---\nname: {{}}\ndescription: >\n  {PDF_DESCRIPTION}\n---\n\n# Body\n"
    make_skill(tmp_path, "pdf-a", folded.format("pdf-a"))
    make_skill(tmp_path, "pdf-b", folded.format("pdf-b"))

    completed = run_skilllint(tmp_path)

    assert completed.stdout.splitlines() == [
        "pdf-b/SKILL.md:3: warning SL204 description overlaps with skill 'pdf-a' (similarity 1.00)",
        "Checked 2 skills: 0 errors, 1 warnings, 0 suppressed",
    ]


def test_skill_with_broken_frontmatter_takes_no_part_in_overlap(tmp_path):
    make_skill(tmp_path, "pdf-a", skill_text("pdf-a", PDF_DESCRIPTION))
    make_skill(tmp_path, "pdf-b", f"---\nname: pdf-b\ndescription: {PDF_DESCRIPTION}: x: [\n---\n")

    completed = run_skilllint(tmp_path)

    assert "SL204" not in completed.stdout
    assert "SL002" in completed.stdout


def test_documented_overlap_demo_prints_the_sl204_line_exactly_once():
    completed = run_skilllint(REPO_ROOT, "samples/overlap", "--exit-zero")

    assert completed.returncode == 0
    lines = completed.stdout.splitlines()
    assert [line for line in lines if "SL204" in line] == [
        "samples/overlap/pdf-tools/SKILL.md:3: warning SL204 "
        "description overlaps with skill 'pdf-helper' (similarity 0.92)"
    ]
    assert lines[-1] == "Checked 2 skills: 0 errors, 1 warnings, 0 suppressed"


def test_samples_run_together_report_each_colliding_pair_once_on_the_later_path():
    completed = run_skilllint(REPO_ROOT, "samples")

    trigger_lines = [line for line in completed.stdout.splitlines() if " SL2" in line]
    assert trigger_lines == [
        "samples/configured/notes-skill/SKILL.md:3: warning SL201 "
        "description is too short to trigger reliably (3 words, want at least 8)",
        "samples/configured/notes-skill/SKILL.md:3: info SL203 "
        "description has no trigger clause such as 'Use when ...'",
        "samples/overlap/pdf-helper/SKILL.md:3: warning SL204 "
        "description overlaps with skill 'samples/frontmatter/pdf-tools' (similarity 0.92)",
        "samples/overlap/pdf-tools/SKILL.md:3: warning SL204 "
        "description overlaps with skill 'samples/frontmatter/pdf-tools' (similarity 1.00)",
        "samples/overlap/pdf-tools/SKILL.md:3: warning SL204 "
        "description overlaps with skill 'pdf-helper' (similarity 0.92)",
    ]
