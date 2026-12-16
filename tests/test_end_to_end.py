"""Run the installed command the way a user does: a subprocess in a real directory tree."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from conftest import GOOD_DESCRIPTION, make_skill

REPO_ROOT = Path(__file__).resolve().parent.parent
GOOD_SKILL = "---\nname: {name}\ndescription: " + GOOD_DESCRIPTION + "\n---\n\n# Body\n"
# Skills in one run need unrelated descriptions, or SL204 adds findings to the expected output.
ROOMS_DESCRIPTION = "Books meeting rooms and sends invites. Use when the user plans a meeting."
TRANSLATE_DESCRIPTION = "Translates text between languages. Use when the user needs translation."
SL005_MESSAGE = (
    "name 'Bad_Name' must be lowercase letters, digits and hyphens, at most 64 characters"
)


def run_skilllint(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "skilllint", "check", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_project_tree_reports_every_problem_in_order_and_skips_vendored_folders(tmp_path):
    make_skill(tmp_path, ".claude/skills/pdf-tools", GOOD_SKILL.format(name="pdf-tools"))
    make_skill(tmp_path, ".claude/skills/no-fm", "# Just notes\n")
    make_skill(
        tmp_path,
        ".claude/skills/scratch",
        f"---\nname: Bad_Name\ndescription: {ROOMS_DESCRIPTION}\nowner: me\n---\n",
    )
    make_skill(
        tmp_path,
        "skills/long",
        f"---\nname: long\ndescription: {TRANSLATE_DESCRIPTION} {'x' * 1025}\n---\n",
    )
    for vendored in (".git/hooks/x", "node_modules/pkg", ".venv/lib/y"):
        make_skill(tmp_path, vendored, "# not a skill\n")

    completed = run_skilllint(tmp_path)

    assert completed.stderr == ""
    assert completed.returncode == 1
    assert completed.stdout.splitlines() == [
        ".claude/skills/no-fm/SKILL.md:1: error SL001 SKILL.md has no YAML frontmatter",
        f".claude/skills/scratch/SKILL.md:2: error SL005 {SL005_MESSAGE}",
        ".claude/skills/scratch/SKILL.md:2: warning SL006 "
        "name 'Bad_Name' does not match folder name 'scratch'",
        ".claude/skills/scratch/SKILL.md:4: info SL008 unknown frontmatter key 'owner'",
        "skills/long/SKILL.md:3: error SL007 description is longer than 1024 characters",
        "Checked 4 skills: 3 errors, 1 warnings",
    ]


@pytest.mark.parametrize("args", [[], ["."], ["SKILL.md"]])
def test_checking_from_inside_a_skill_folder_does_not_misreport_the_folder_name(tmp_path, args):
    skill_path = make_skill(tmp_path, "pdf-tools", GOOD_SKILL.format(name="pdf-tools"))

    completed = run_skilllint(skill_path.parent, *args)

    assert completed.stdout == "Checked 1 skills: 0 errors, 0 warnings\n"
    assert completed.returncode == 0


def test_warnings_and_info_print_but_do_not_fail_the_run(tmp_path):
    make_skill(
        tmp_path,
        "renamed-dir",
        f"---\nname: pdf-tools\ndescription: {GOOD_DESCRIPTION}\nowner: me\n---\n",
    )

    completed = run_skilllint(tmp_path)

    assert completed.returncode == 0
    assert completed.stdout.splitlines() == [
        "renamed-dir/SKILL.md:2: warning SL006 "
        "name 'pdf-tools' does not match folder name 'renamed-dir'",
        "renamed-dir/SKILL.md:4: info SL008 unknown frontmatter key 'owner'",
        "Checked 1 skills: 0 errors, 1 warnings",
    ]


def test_quoted_name_key_still_points_at_its_own_line(tmp_path):
    make_skill(tmp_path, "scratch", '---\n"name": Bad_Name\ndescription: ok\n---\n')

    completed = run_skilllint(tmp_path)

    assert f"scratch/SKILL.md:2: error SL005 {SL005_MESSAGE}" in completed.stdout.splitlines()


def test_crlf_file_reports_correct_lines_and_no_carriage_returns(tmp_path):
    skill_path = make_skill(tmp_path, "scratch", "")
    skill_path.write_bytes(
        b"---\r\nname: Bad_Name\r\ndescription: ok\r\nbad: [unclosed\r\n---\r\n# Body\r\n"
    )

    completed = run_skilllint(tmp_path)

    assert "\r" not in completed.stdout
    lines = completed.stdout.splitlines()
    assert lines[0].startswith("scratch/SKILL.md:4: error SL002 frontmatter is not valid YAML: ")
    assert lines[-1] == "Checked 1 skills: 1 errors, 0 warnings"
    assert len(lines) == 2


def test_overlapping_arguments_and_outside_paths_are_reported_once(tmp_path):
    project = tmp_path / "project"
    outside = tmp_path / "elsewhere"
    broken = make_skill(project, "broken", f"---\ndescription: {GOOD_DESCRIPTION}\n---\n")
    make_skill(outside, "other", "---\nname: other\n---\n")

    completed = run_skilllint(project, ".", "broken", str(broken))

    assert completed.stdout.splitlines() == [
        "broken/SKILL.md:1: error SL003 frontmatter is missing required field 'name'",
        "Checked 1 skills: 1 errors, 0 warnings",
    ]

    completed = run_skilllint(project, str(outside))

    assert completed.stdout.splitlines() == [
        f"{outside / 'other' / 'SKILL.md'}:1: error SL004 "
        "frontmatter is missing required field 'description'",
        "Checked 1 skills: 1 errors, 0 warnings",
    ]


def test_documented_demo_on_the_frontmatter_samples():
    completed = run_skilllint(REPO_ROOT, "samples/frontmatter", "--exit-zero")

    assert completed.returncode == 0
    assert completed.stdout.splitlines() == [
        "samples/frontmatter/broken-name/SKILL.md:1: error SL003 "
        "frontmatter is missing required field 'name'",
        "Checked 2 skills: 1 errors, 0 warnings",
    ]


def test_empty_name_value_is_not_reported_as_the_text_none(tmp_path):
    make_skill(tmp_path, "scratch", "---\nname:\ndescription: ok\n---\n")

    completed = run_skilllint(tmp_path)

    assert "'None'" not in completed.stdout
    assert completed.returncode == 1
