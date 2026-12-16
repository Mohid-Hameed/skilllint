"""Run `skilllint check` on a git checkout that has a config file and suppression comments."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest
from conftest import PDF_READER_DESCRIPTION, make_skill

REPORT_DESCRIPTION = (
    "Builds quarterly sales reports from CSV exports. Use when the user asks for a sales report."
)
SKILL_HEAD = "---\nname: {name}\ndescription: {description}\n---\n"
REPORT_BODY = (
    "\n# Report\n\n"
    "<!-- skilllint-disable-next-line SL101 -->\n"
    "Run `python scripts/build.py`, then `python scripts/missing.py`.\n"
    "Then run `python scripts/other_missing.py`.\n"
)
MISSING_SCRIPT_LINE = "Run `python scripts/missing.py`.\n"
REPO_ROOT = Path(__file__).parent.parent
ROOT_CONFIG = 'disable = ["SL203"]\n\n[severity]\nSL104 = "warning"\nSL101 = "info"\n'


def run_skilllint(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "skilllint", "check", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def write_skills(root: Path, report_body: str = REPORT_BODY) -> None:
    make_skill(
        root,
        ".claude/skills/report",
        SKILL_HEAD.format(name="report", description=REPORT_DESCRIPTION) + report_body,
        files={
            "scripts/build.py": "#!/usr/bin/env python3\nprint('build')\n",
            "assets/logo.txt": "logo\n",
        },
    )
    make_skill(
        root,
        ".claude/skills/pdf-reader",
        SKILL_HEAD.format(name="pdf-reader", description=PDF_READER_DESCRIPTION)
        + "\n<!-- skilllint-disable SL204 -->\n# Reader\n",
    )
    make_skill(
        root,
        ".claude/skills/pdf-extractor",
        SKILL_HEAD.format(
            name="pdf-extractor",
            description=PDF_READER_DESCRIPTION.replace("read a PDF", "extract a PDF"),
        )
        + "\n# Extractor\n",
    )


def write_missing_script_skill(
    root: Path, folder: str, name: str, directive: str | None = None, newline: str = "\n"
) -> None:
    """A skill whose only problem is a dead script path, optionally under a directive."""
    text = SKILL_HEAD.format(name=name, description=REPORT_DESCRIPTION) + "\n"
    if directive:
        text += directive + "\n"
    text = (text + MISSING_SCRIPT_LINE).replace("\n", newline)
    skill_dir = root / folder
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_bytes(text.encode("utf-8"))


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    write_skills(tmp_path)
    (tmp_path / ".skilllint.toml").write_text(ROOT_CONFIG, encoding="utf-8")
    return tmp_path


def test_text_run_applies_the_config_and_counts_each_comment_suppression(checkout):
    completed = run_skilllint(checkout, ".")

    assert completed.stderr == ""
    assert completed.returncode == 0
    assert completed.stdout.splitlines() == [
        ".claude/skills/report/SKILL.md:1: warning SL104 bundled file is never referenced: "
        "assets/logo.txt",
        ".claude/skills/report/SKILL.md:10: info SL101 referenced file does not exist: "
        "scripts/other_missing.py",
        "Checked 3 skills: 0 errors, 1 warnings, 2 suppressed",
    ]


def test_json_summary_counts_suppressed_findings_and_matches_the_text_run(checkout):
    text_run = run_skilllint(checkout, ".")
    json_run = run_skilllint(checkout, ".", "--format", "json")

    document = json.loads(json_run.stdout)
    assert document["summary"] == {
        "skills": 3,
        "errors": 0,
        "warnings": 1,
        "infos": 1,
        "suppressed": 2,
    }
    assert [(f["path"], f["line"], f["rule"], f["severity"]) for f in document["findings"]] == [
        (".claude/skills/report/SKILL.md", 1, "SL104", "warning"),
        (".claude/skills/report/SKILL.md", 10, "SL101", "info"),
    ]
    assert text_run.stdout.splitlines()[-1].endswith("2 suppressed")


def test_suppression_comments_hide_exactly_the_findings_the_baseline_run_reports_extra(checkout):
    write_skills(checkout, REPORT_BODY.replace("<!-- skilllint-disable-next-line SL101 -->\n", ""))
    pdf_reader = checkout / ".claude/skills/pdf-reader/SKILL.md"
    pdf_reader.write_text(pdf_reader.read_text().replace("<!-- skilllint-disable SL204 -->\n", ""))
    baseline = json.loads(run_skilllint(checkout, ".", "--format", "json").stdout)

    write_skills(checkout)
    commented = json.loads(run_skilllint(checkout, ".", "--format", "json").stdout)

    # Removing the comment line shifts later findings by one, so compare without line numbers.
    def identities(document: dict) -> list[tuple[str, str, str]]:
        return [(f["path"], f["rule"], f["message"]) for f in document["findings"]]

    hidden = [f for f in identities(baseline) if f not in identities(commented)]
    assert sorted((rule, "missing.py" in message) for _, rule, message in hidden) == [
        ("SL101", True),
        ("SL204", False),
    ]
    assert baseline["summary"]["suppressed"] == 0
    assert commented["summary"]["suppressed"] == len(hidden) == 2


def test_suppressing_the_only_error_changes_the_exit_code(tmp_path):
    write_missing_script_skill(tmp_path, "report", "report")
    unsuppressed = run_skilllint(tmp_path, "report")
    write_missing_script_skill(
        tmp_path, "report", "report", "<!-- skilllint-disable-next-line SL101 -->"
    )
    suppressed = run_skilllint(tmp_path, "report", "--fail-on", "info")

    assert unsuppressed.returncode == 1
    assert "error SL101" in unsuppressed.stdout
    assert unsuppressed.stdout.endswith("Checked 1 skills: 1 errors, 0 warnings, 0 suppressed\n")
    assert suppressed.returncode == 0
    assert suppressed.stdout == "Checked 1 skills: 0 errors, 0 warnings, 1 suppressed\n"


def test_sarif_omits_suppressed_and_disabled_findings_and_uses_the_overridden_level(checkout):
    completed = run_skilllint(checkout, ".", "--format", "sarif", "--fail-on", "warning")

    log = json.loads(completed.stdout)
    results = log["runs"][0]["results"]
    assert completed.returncode == 1
    assert [
        (
            unquote(r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]),
            r["locations"][0]["physicalLocation"]["region"]["startLine"],
            r["ruleId"],
            r["level"],
        )
        for r in results
    ] == [
        (".claude/skills/report/SKILL.md", 1, "SL104", "warning"),
        (".claude/skills/report/SKILL.md", 10, "SL101", "note"),
    ]


def test_a_comment_silences_only_its_own_file_even_when_line_numbers_match(tmp_path):
    directive = "<!-- skilllint-disable-next-line SL101 -->"
    write_missing_script_skill(tmp_path, "skills/alpha", "alpha")
    write_missing_script_skill(tmp_path, "skills/beta", "beta", directive)
    # CRLF files must keep the comment attached to the line below it.
    write_missing_script_skill(tmp_path, "skills/gamma", "gamma", directive, newline="\r\n")

    completed = run_skilllint(tmp_path, "skills", "--format", "json")

    document = json.loads(completed.stdout)
    # The three skills share a description on purpose; only the SL101 findings are under test.
    assert [
        (f["path"], f["line"], f["rule"]) for f in document["findings"] if f["rule"] == "SL101"
    ] == [("skills/alpha/SKILL.md", 6, "SL101")]
    assert document["summary"]["suppressed"] == 2
    assert completed.returncode == 1


def test_config_is_found_from_the_first_path_and_config_flag_wins(checkout):
    nested = checkout / ".claude" / "skills"
    other = checkout / "strict.toml"
    other.write_text('[severity]\nSL101 = "error"\n', encoding="utf-8")

    from_subdirectory = run_skilllint(nested, "report", "--format", "json")
    from_file = run_skilllint(nested, "report/SKILL.md", "pdf-reader/SKILL.md", "--format", "json")
    overridden = run_skilllint(nested, "report", "--config", str(other), "--format", "json")

    def rules(completed: subprocess.CompletedProcess[str]) -> dict[str, str]:
        return {f["rule"]: f["severity"] for f in json.loads(completed.stdout)["findings"]}

    assert rules(from_subdirectory) == {"SL104": "warning", "SL101": "info"}
    assert rules(from_file) == rules(from_subdirectory)
    assert rules(overridden) == {"SL104": "info", "SL101": "error"}
    assert overridden.returncode == 1
    assert from_subdirectory.returncode == from_file.returncode == 0


def test_unknown_rule_id_in_the_discovered_config_is_exit_two_with_no_report(checkout):
    (checkout / ".skilllint.toml").write_text('disable = ["SL203", "SL999"]\n', encoding="utf-8")

    plain = run_skilllint(checkout, ".")
    machine = run_skilllint(checkout, ".", "--format", "json", "--exit-zero")

    for completed in (plain, machine):
        assert completed.returncode == 2
        assert completed.stdout == ""
        assert "SL999" in completed.stderr
        assert ".skilllint.toml" in completed.stderr
        assert "Traceback" not in completed.stderr


def test_documented_demo_on_the_configured_samples():
    completed = run_skilllint(REPO_ROOT, "samples/configured", "--exit-zero")

    assert completed.returncode == 0
    assert completed.stderr == ""
    assert completed.stdout.splitlines() == [
        "samples/configured/notes-skill/SKILL.md:3: warning SL201 "
        "description is too short to trigger reliably (3 words, want at least 8)",
        "Checked 1 skills: 0 errors, 1 warnings, 2 suppressed",
    ]
