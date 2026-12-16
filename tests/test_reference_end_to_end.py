"""Reference checks through the installed command, on skill folders laid out like real projects."""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest
from conftest import GOOD_DESCRIPTION, make_skill
from test_end_to_end import REPO_ROOT, run_skilllint

REPORT_BUILDER = """\
---
name: report-builder
description: Builds reports from CSV files. Use when the user asks for a report.
---

# Report builder

Run `python scripts/build.py input.csv`.
Spreadsheets go through `scripts/convert.py` first.
Read [the guide](references/format.md#layout) or [the old guide](references/legacy.md).
Branding: ![logo](assets/logo.txt) and [shared notes](../shared/notes.md).
Not files: [docs](https://example.com/scripts/none.py) and [top](#top).

```bash
bash scripts/clean.sh --force
python scripts/build.py --out build/out.md
```
"""


@pytest.mark.skipif(shutil.which("git") is None, reason="needs the git command")
def test_git_checkout_with_two_skills_prints_every_reference_problem_in_order(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    skills = tmp_path / ".claude" / "skills"
    make_skill(
        tmp_path,
        ".claude/skills/report-builder",
        REPORT_BUILDER,
        {
            "scripts/build.py": "#!/usr/bin/env python3\n",
            "scripts/clean.sh": "rm -rf build\n",
            "references/format.md": "# Format\n",
            "assets/logo.txt": "logo\n",
            "assets/unused.txt": "never mentioned\n",
        },
    )
    make_skill(
        tmp_path,
        ".claude/skills/pdf-tools",
        f"---\nname: Pdf_Tools\ndescription: {GOOD_DESCRIPTION}\n---\nRun `scripts/split.py`.\n",
        {"scripts/split.py": "#!/usr/bin/env python3\n"},
    )
    (skills / "report-builder" / "scripts" / "clean.sh").chmod(0o644)
    make_skill(tmp_path, ".git/cache", "Run `scripts/ghost.py`\n")
    make_skill(tmp_path, "node_modules/pkg", "Run `scripts/ghost.py`\n")

    completed = run_skilllint(tmp_path)

    assert completed.stderr == ""
    assert completed.returncode == 1
    assert completed.stdout.splitlines() == [
        ".claude/skills/pdf-tools/SKILL.md:2: error SL005 name 'Pdf_Tools' must be lowercase "
        "letters, digits and hyphens, at most 64 characters",
        ".claude/skills/pdf-tools/SKILL.md:2: warning SL006 "
        "name 'Pdf_Tools' does not match folder name 'pdf-tools'",
        ".claude/skills/report-builder/SKILL.md:1: info SL104 "
        "bundled file is never referenced: assets/unused.txt",
        ".claude/skills/report-builder/SKILL.md:9: error SL101 "
        "referenced file does not exist: scripts/convert.py",
        ".claude/skills/report-builder/SKILL.md:10: error SL101 "
        "referenced file does not exist: references/legacy.md",
        ".claude/skills/report-builder/SKILL.md:11: error SL102 "
        "reference escapes the skill folder: ../shared/notes.md",
        ".claude/skills/report-builder/SKILL.md:15: warning SL103 "
        "script is not executable and has no shebang: scripts/clean.sh",
        "Checked 2 skills: 4 errors, 2 warnings, 0 suppressed",
    ]


def test_script_without_shebang_warns_until_it_gets_the_exec_bit(tmp_path):
    make_skill(
        tmp_path,
        "runner",
        f"---\nname: runner\ndescription: {GOOD_DESCRIPTION}\n---\nRun `bash scripts/task.sh`.\n",
        {"scripts/task.sh": "echo task\n"},
    )
    script = tmp_path / "runner" / "scripts" / "task.sh"
    script.chmod(0o644)

    warned = run_skilllint(tmp_path)
    script.chmod(0o755)
    fixed = run_skilllint(tmp_path)

    assert warned.returncode == 0
    assert warned.stdout.splitlines() == [
        "runner/SKILL.md:5: warning SL103 script is not executable and has no shebang: "
        "scripts/task.sh",
        "Checked 1 skills: 0 errors, 1 warnings, 0 suppressed",
    ]
    assert fixed.returncode == 0
    assert fixed.stdout == "Checked 1 skills: 0 errors, 0 warnings, 0 suppressed\n"


def test_each_skill_resolves_references_against_its_own_folder_not_the_working_directory(
    tmp_path,
):
    body = "---\nname: {name}\ndescription: {description}\n---\nRun `scripts/only-here.py`.\n"
    make_skill(
        tmp_path,
        "has-script",
        body.format(name="has-script", description=GOOD_DESCRIPTION),
        {"scripts/only-here.py": "#!/usr/bin/env python3\n"},
    )
    # A different description keeps SL204 out of the expected output.
    make_skill(
        tmp_path,
        "no-script",
        body.format(
            name="no-script",
            description="Books meeting rooms and sends invites. Use when the user plans a meeting.",
        ),
    )
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "only-here.py").write_text("#!/usr/bin/env python3\n")

    completed = run_skilllint(tmp_path, ".")

    assert completed.returncode == 1
    assert completed.stdout.splitlines() == [
        "no-script/SKILL.md:5: error SL101 referenced file does not exist: scripts/only-here.py",
        "Checked 2 skills: 1 errors, 0 warnings, 0 suppressed",
    ]


def test_reference_lines_stay_correct_with_bom_crlf_and_unicode_separators(tmp_path):
    skill_path = make_skill(tmp_path, "crlf", "")
    skill_path.write_bytes(
        "﻿---\r\nname: crlf\r\ndescription: |\r\n  Converts files between formats.\r\n"
        "  Use when the user asks for a conversion.\r\n---\r\n"
        "\r\nsplit inside\x0cone line\r\n"
        "Run `scripts/gone.py`.\r\n"
        "```sh\r\npython scripts/gone-too.py\r\n```\r\n".encode()
    )

    completed = run_skilllint(tmp_path)

    assert "\r" not in completed.stdout
    assert completed.stdout.splitlines() == [
        "crlf/SKILL.md:9: error SL101 referenced file does not exist: scripts/gone.py",
        "crlf/SKILL.md:11: error SL101 referenced file does not exist: scripts/gone-too.py",
        "Checked 1 skills: 2 errors, 0 warnings, 0 suppressed",
    ]


def test_documented_demo_on_the_reference_samples():
    completed = run_skilllint(REPO_ROOT, "samples/references", "--exit-zero")

    assert completed.returncode == 0
    assert completed.stdout.splitlines() == [
        "samples/references/report-builder/SKILL.md:1: info SL104 "
        "bundled file is never referenced: assets/logo.txt",
        "samples/references/report-builder/SKILL.md:10: error SL101 "
        "referenced file does not exist: scripts/convert.py",
        "Checked 1 skills: 1 errors, 0 warnings, 0 suppressed",
    ]


def test_missing_target_in_an_angle_bracket_link_with_spaces_is_reported(tmp_path):
    make_skill(
        tmp_path,
        "spaced",
        f"---\nname: spaced\ndescription: {GOOD_DESCRIPTION}\n---\n"
        "[present](<references/my guide.md>) and [absent](<references/lost guide.md>).\n",
        {"references/my guide.md": "# Guide\n"},
    )

    completed = run_skilllint(tmp_path)

    assert completed.stdout.splitlines() == [
        "spaced/SKILL.md:5: error SL101 referenced file does not exist: references/lost guide.md",
        "Checked 1 skills: 1 errors, 0 warnings, 0 suppressed",
    ]


def test_percent_encoded_link_to_an_existing_file_with_a_space_is_not_reported(tmp_path):
    make_skill(
        tmp_path,
        "encoded",
        f"---\nname: encoded\ndescription: {GOOD_DESCRIPTION}\n---\n"
        "Read [the guide](references/my%20guide.md).\n",
        {"references/my guide.md": "# Guide\n"},
    )

    completed = run_skilllint(tmp_path)

    assert completed.stdout == "Checked 1 skills: 0 errors, 0 warnings, 0 suppressed\n"


@pytest.mark.skipif(os.name == "nt", reason="needs POSIX file modes")
def test_script_in_a_top_level_folder_starting_with_two_dots_is_still_checked(tmp_path):
    make_skill(
        tmp_path,
        "dotted",
        f"---\nname: dotted\ndescription: {GOOD_DESCRIPTION}\n---\nRun `..tools/go.sh`.\n",
        {"..tools/go.sh": "echo go\n"},
    )
    (tmp_path / "dotted" / "..tools" / "go.sh").chmod(0o644)

    completed = run_skilllint(tmp_path)

    assert completed.stdout.splitlines() == [
        "dotted/SKILL.md:5: warning SL103 script is not executable and has no shebang: "
        "..tools/go.sh",
        "Checked 1 skills: 0 errors, 1 warnings, 0 suppressed",
    ]
