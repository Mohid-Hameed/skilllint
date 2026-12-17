import re
import shlex
import subprocess
import sys
from pathlib import Path

import yaml
from conftest import GOOD_DESCRIPTION, make_skill

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def hook_definition() -> dict[str, object]:
    document = yaml.safe_load((PROJECT_ROOT / ".pre-commit-hooks.yaml").read_text("utf-8"))
    assert isinstance(document, list) and len(document) == 1
    return document[0]


def test_hook_file_defines_the_documented_hook():
    hook = hook_definition()
    assert hook["id"] == "skilllint"
    assert hook["entry"] == "skilllint check"
    assert hook["language"] == "python"
    assert hook["pass_filenames"] is False
    assert hook["args"] == ["."]
    assert hook["name"].strip()


def test_hook_pattern_selects_skill_files_config_and_bundled_folders_only():
    pattern = re.compile(hook_definition()["files"])
    for path in [
        "SKILL.md",
        ".skilllint.toml",
        "scripts/run.py",
        "references/x.md",
        "assets/logo.png",
        "skills/.skilllint.toml",
        "skills/pdf-tools/SKILL.md",
        "skills/pdf-tools/scripts/run.py",
        "skills/pdf tools/references/guía ü.md",
        "skills/pdf-tools/assets/logo.png",
    ]:
        assert pattern.search(path), path
    for path in [
        "README.md",
        "skills/pdf-tools/notes.md",
        "skills/pdf-tools/SKILL.md.bak",
        "OLD_SKILL.md",
        "docs/skilllint.toml",
        "src/skilllint/cli.py",
    ]:
        assert not pattern.search(path), path


def test_hook_command_reports_the_same_findings_as_a_direct_check(tmp_path):
    make_skill(
        tmp_path / "skills",
        "report-builder",
        f"---\nname: report-builder\ndescription: {GOOD_DESCRIPTION}\n---\n"
        "Run `python scripts/missing.py`.\n",
    )
    hook = hook_definition()
    hooked = [sys.executable, "-m", "skilllint", *shlex.split(hook["entry"])[1:], *hook["args"]]
    direct = [sys.executable, "-m", "skilllint", "check", "."]

    hooked_run = subprocess.run(hooked, cwd=tmp_path, capture_output=True, text=True, check=False)
    direct_run = subprocess.run(direct, cwd=tmp_path, capture_output=True, text=True, check=False)

    assert hooked_run.returncode == direct_run.returncode == 1
    assert hooked_run.stdout == direct_run.stdout
    assert "SL101" in hooked_run.stdout
