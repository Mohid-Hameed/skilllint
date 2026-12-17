"""Use `rules`, `explain` and the pre-commit hook the way a user does, on a realistic checkout."""

from __future__ import annotations

import contextlib
import io
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from conftest import GOOD_DESCRIPTION, PDF_READER_DESCRIPTION, ROOMS_DESCRIPTION, make_skill

from skilllint.cli import main

PROJECT_ROOT = Path(__file__).parent.parent
FINDING_LINE = re.compile(r"^.+:\d+: (error|warning|info) (SL\d{3}) ")
SARIF_LEVELS = {"error": "error", "warning": "warning", "info": "note"}


def run_skilllint(cwd: Path, *args: str) -> SimpleNamespace:
    """Run `main` in-process from `cwd`; finding paths are relative to the working directory."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with (
        contextlib.chdir(cwd),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
    ):
        returncode = main(list(args))
    return SimpleNamespace(
        returncode=returncode, stdout=stdout.getvalue(), stderr=stderr.getvalue()
    )


def skill_text(name: str, description: str, body: str = "# Skill\n", extra: str = "") -> str:
    return f"---\nname: {name}\ndescription: {description}\n{extra}---\n{body}"


def hook_definition() -> dict[str, object]:
    return yaml.safe_load((PROJECT_ROOT / ".pre-commit-hooks.yaml").read_text("utf-8"))[0]


def write_messy_checkout(root: Path) -> None:
    """Skills that between them trip frontmatter, reference and trigger rules."""
    skills = root / "skills"
    make_skill(
        skills,
        "report-builder",
        skill_text(
            "report-builder",
            GOOD_DESCRIPTION,
            "Run `python scripts/missing.py` and `python scripts/plain.py`.\n"
            "See [guide](../outside.md).\n",
            extra="extra: 1\n",
        ),
        {"scripts/plain.py": "print(1)\n", "assets/orphan.txt": "x"},
    )
    make_skill(skills, "vague-one", skill_text("vague-one", "Helps with stuff"))
    make_skill(skills, "pdf-one", skill_text("pdf-one", PDF_READER_DESCRIPTION))
    make_skill(
        skills,
        "pdf-two",
        skill_text("pdf-two", PDF_READER_DESCRIPTION.replace("a PDF", "a PDF file")),
    )
    make_skill(skills, "rooms", skill_text("Wrong_Name", ROOMS_DESCRIPTION))
    make_skill(skills, "bare", "no frontmatter here\n")
    make_skill(skills, "broken-yaml", "---\nname: [oops\n---\nbody\n")
    # A vendored skill and git's own folder must stay out of the report.
    make_skill(root / "node_modules", "dep", "no frontmatter\n")
    make_skill(root / ".git", "hooks", "no frontmatter\n")


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    write_messy_checkout(tmp_path)
    return tmp_path


def listed_rules(cwd: Path) -> dict[str, tuple[str, str, str]]:
    listing = run_skilllint(cwd, "rules")
    assert listing.returncode == 0
    parsed = {}
    for line in listing.stdout.splitlines():
        rule_id, slug, severity, summary = line.split(" ", 3)
        parsed[rule_id] = (slug, severity, summary)
    return parsed


def test_every_rule_id_in_a_real_report_can_be_explained_with_its_reported_severity(checkout):
    report = run_skilllint(checkout, "check", ".", "--fail-on", "never")
    assert report.returncode == 0
    matches = [FINDING_LINE.match(line) for line in report.stdout.splitlines()[:-1]]
    assert all(matches), report.stdout
    severity_by_rule = {match.group(2): match.group(1) for match in matches}
    assert len(severity_by_rule) >= 12, report.stdout

    catalogue = listed_rules(checkout)
    for rule_id, severity in severity_by_rule.items():
        explained = run_skilllint(checkout, "explain", rule_id)
        assert explained.returncode == 0, rule_id
        slug = catalogue[rule_id][0]
        assert explained.stdout.startswith(f"{rule_id} {slug} ({severity})\n"), rule_id


def test_report_skips_vendored_and_git_folders(checkout):
    report = run_skilllint(checkout, "check", ".", "--format", "json", "--fail-on", "never")
    document = json.loads(report.stdout)
    paths = {finding["path"] for finding in document["findings"]}
    assert not any("node_modules" in path or ".git/" in path for path in paths), paths
    assert document["summary"]["skills"] == 7


def test_sarif_rule_catalogue_and_levels_match_the_rules_command(checkout):
    catalogue = listed_rules(checkout)
    sarif = json.loads(run_skilllint(checkout, "check", ".", "--format", "sarif").stdout)
    driver = sarif["runs"][0]["tool"]["driver"]
    assert {
        rule["id"]: (rule["name"], rule["shortDescription"]["text"]) for rule in driver["rules"]
    } == {rule_id: (slug, summary) for rule_id, (slug, _, summary) in catalogue.items()}

    results = sarif["runs"][0]["results"]
    assert results
    for result in results:
        assert result["level"] == SARIF_LEVELS[catalogue[result["ruleId"]][1]], result["ruleId"]


def test_config_changes_reported_severity_but_not_what_rules_and_explain_print(checkout):
    before = listed_rules(checkout)
    explained_before = run_skilllint(checkout, "explain", "SL104").stdout
    (checkout / ".skilllint.toml").write_text('[severity]\nSL104 = "error"\n', encoding="utf-8")

    report = json.loads(run_skilllint(checkout, "check", ".", "--format", "json").stdout)
    unreferenced = [finding for finding in report["findings"] if finding["rule"] == "SL104"]
    assert unreferenced
    assert {finding["severity"] for finding in unreferenced} == {"error"}

    assert listed_rules(checkout) == before
    assert run_skilllint(checkout, "explain", "SL104").stdout == explained_before
    assert explained_before.startswith("SL104 unreferenced-file (info)\n")


def test_hook_command_from_the_hook_file_matches_a_direct_check_at_the_repository_root(checkout):
    hook = hook_definition()
    command = [sys.executable, "-m", "skilllint", *shlex.split(hook["entry"])[1:], *hook["args"]]
    hooked = subprocess.run(command, cwd=checkout, capture_output=True, text=True, check=False)
    direct = run_skilllint(checkout, "check", ".")
    assert hooked.returncode == direct.returncode == 1
    assert hooked.stdout == direct.stdout
    assert "SL101" in hooked.stdout


def test_hook_pattern_selects_skill_files_and_their_bundled_folders_only(checkout):
    pattern = re.compile(hook_definition()["files"])
    tracked = sorted(
        path.relative_to(checkout).as_posix()
        for path in (checkout / "skills").rglob("*")
        if path.is_file()
    )
    selected = {path for path in tracked if pattern.search(path)}
    expected = {
        path
        for path in tracked
        if path.endswith("SKILL.md")
        or any(f"/{folder}/" in path for folder in ("scripts", "references", "assets"))
    }
    assert selected == expected
    assert "skills/report-builder/scripts/plain.py" in selected
    assert "skills/report-builder/assets/orphan.txt" in selected


def test_clean_checkout_passes_even_at_the_strictest_threshold(tmp_path):
    make_skill(
        tmp_path / "skills",
        "report-builder",
        skill_text("report-builder", GOOD_DESCRIPTION, "Run `python scripts/build.py`.\n"),
        {"scripts/build.py": "#!/usr/bin/env python3\nprint(1)\n"},
    )
    make_skill(tmp_path / "skills", "rooms", skill_text("rooms", ROOMS_DESCRIPTION))
    passed = run_skilllint(tmp_path, "check", ".", "--fail-on", "info")
    assert passed.returncode == 0, passed.stdout
    assert passed.stdout.strip().endswith("Checked 2 skills: 0 errors, 0 warnings, 0 suppressed")


def test_rules_and_explain_work_from_inside_a_skill_folder(checkout):
    folder = checkout / "skills" / "bare"
    assert run_skilllint(folder, "rules").stdout == run_skilllint(checkout, "rules").stdout
    explained = run_skilllint(folder, "explain", "sl101")
    assert explained.returncode == 0
    assert explained.stdout.startswith("SL101 missing-file (error)\n")
