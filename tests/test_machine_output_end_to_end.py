"""Run `skilllint check` as a CI job would: a subprocess inside a git checkout of a real project."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest
from conftest import GOOD_DESCRIPTION, PDF_READER_DESCRIPTION, ROOMS_DESCRIPTION, make_skill

REPO_ROOT = Path(__file__).resolve().parent.parent
TEXT_LINE = re.compile(
    r"^(?P<path>.+):(?P<line>\d+): (?P<severity>\w+) (?P<rule>SL\d+) (?P<message>.+)$"
)
SARIF_LEVEL = {"error": "error", "warning": "warning", "info": "note"}


def run_skilllint(
    cwd: Path, *args: str, stdout=subprocess.PIPE
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "skilllint", "check", *args],
        cwd=cwd,
        stdout=stdout,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """A git checkout whose skills trigger an error, warnings and infos."""
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)

    make_skill(
        tmp_path,
        ".claude/skills/report",
        "---\n"
        "name: report\n"
        f"description: {ROOMS_DESCRIPTION}\n"
        "owner: me\n"
        "---\n\n"
        "Run `python scripts/build.py in.csv`, then `python scripts/missing.py`.\n"
        "See [the guide](references/format.md) and [secrets](../secret.md).\n",
        files={"scripts/build.py": "print('build')\n", "references/orphan.md": "unused\n"},
    )
    make_skill(
        tmp_path,
        "skills/pdf-reader",
        f"---\nname: pdf-reader\ndescription: {PDF_READER_DESCRIPTION}\n---\n# Reader\n",
    )
    make_skill(
        tmp_path,
        "skills/pdf-extractor",
        "---\nname: pdf-extractor\n"
        f"description: {PDF_READER_DESCRIPTION.replace('read a PDF', 'extract a PDF')}\n---\n# X\n",
    )
    make_skill(
        tmp_path, "skills/vague skill", "---\nname: vague\ndescription: helps with stuff\n---\n"
    )
    make_skill(tmp_path, "skills/no-frontmatter", "# Just notes\n")
    return tmp_path


def parse_text(output: str) -> tuple[list[dict[str, str]], str]:
    *finding_lines, summary_line = output.splitlines()
    return [TEXT_LINE.match(line).groupdict() for line in finding_lines], summary_line


def test_text_json_and_sarif_describe_the_same_findings_in_the_same_order(checkout):
    text_run = run_skilllint(checkout, ".")
    json_run = run_skilllint(checkout, ".", "--format", "json")
    sarif_run = run_skilllint(checkout, ".", "--format", "sarif")

    assert text_run.stderr == json_run.stderr == sarif_run.stderr == ""
    assert text_run.returncode == json_run.returncode == sarif_run.returncode == 1
    text_findings, _ = parse_text(text_run.stdout)
    from_json = json.loads(json_run.stdout)["findings"]
    from_sarif = json.loads(sarif_run.stdout)["runs"][0]["results"]

    assert {finding["rule"] for finding in from_json} >= {
        "SL001", "SL101", "SL102", "SL104", "SL201", "SL202", "SL204", "SL006", "SL008",
    }  # fmt: skip
    assert [
        (f["path"], int(f["line"]), f["severity"], f["rule"], f["message"]) for f in text_findings
    ] == [(f["path"], f["line"], f["severity"], f["rule"], f["message"]) for f in from_json]
    assert [
        (
            unquote(r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]),
            r["locations"][0]["physicalLocation"]["region"]["startLine"],
            r["level"],
            r["ruleId"],
            r["message"]["text"],
        )
        for r in from_sarif
    ] == [
        (f["path"], f["line"], SARIF_LEVEL[f["severity"]], f["rule"], f["message"])
        for f in from_json
    ]


def test_json_summary_matches_the_findings_and_the_text_summary_line(checkout):
    text_run = run_skilllint(checkout, ".")
    json_run = run_skilllint(checkout, ".", "--format", "json")

    document = json.loads(json_run.stdout)
    by_severity = [f["severity"] for f in document["findings"]]
    _, summary_line = parse_text(text_run.stdout)

    assert document["summary"] == {
        "skills": 5,
        "errors": by_severity.count("error"),
        "warnings": by_severity.count("warning"),
        "infos": by_severity.count("info"),
    }
    assert document["summary"]["errors"] > 0 and document["summary"]["infos"] > 0
    assert summary_line == (
        f"Checked 5 skills: {document['summary']['errors']} errors, "
        f"{document['summary']['warnings']} warnings"
    )
    assert json_run.stdout == json.dumps(document, indent=2, sort_keys=True) + "\n"


def test_git_internals_are_not_scanned_and_paths_use_forward_slashes(checkout):
    (checkout / ".git" / "SKILL.md").write_text("# not a skill\n", encoding="utf-8")

    json_run = run_skilllint(checkout, ".", "--format", "json")
    sarif_run = run_skilllint(checkout, ".", "--format", "sarif")

    paths = {f["path"] for f in json.loads(json_run.stdout)["findings"]}
    uris = {
        r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        for r in json.loads(sarif_run.stdout)["runs"][0]["results"]
    }
    assert paths == {unquote(uri) for uri in uris}
    assert "skills/vague%20skill/SKILL.md" in uris
    assert ".claude/skills/report/SKILL.md" in paths
    assert "skills/vague skill/SKILL.md" in paths
    assert not any(path.startswith(".git/") or "\\" in path for path in paths)


@pytest.mark.parametrize(
    ("fail_on", "expected_exit"),
    [("error", 1), ("warning", 1), ("info", 1), ("never", 0)],
)
def test_threshold_decides_the_exit_code_but_the_document_is_always_complete(
    checkout, fail_on, expected_exit
):
    baseline = json.loads(run_skilllint(checkout, ".", "--format", "json").stdout)

    completed = run_skilllint(checkout, ".", "--format", "sarif", "--fail-on", fail_on)

    assert completed.returncode == expected_exit
    results = json.loads(completed.stdout)["runs"][0]["results"]
    assert len(results) == len(baseline["findings"])


@pytest.mark.parametrize(
    ("fail_on", "expected_exit"),
    [("error", 0), ("warning", 1), ("info", 1), ("never", 0)],
)
def test_a_project_with_only_warnings_and_infos_fails_from_the_matching_threshold(
    tmp_path, fail_on, expected_exit
):
    make_skill(
        tmp_path,
        "skills/renamed-dir",
        f"---\nname: pdf-tools\ndescription: {GOOD_DESCRIPTION}\nowner: me\n---\n",
    )

    completed = run_skilllint(tmp_path, ".", "--format", "json", "--fail-on", fail_on)

    document = json.loads(completed.stdout)
    assert document["summary"] == {"skills": 1, "errors": 0, "warnings": 1, "infos": 1}
    assert completed.returncode == expected_exit


def test_sarif_redirected_to_a_file_in_the_checked_tree_is_valid_and_not_a_skill(checkout):
    report = checkout / "skilllint.sarif"

    with report.open("w", encoding="utf-8") as sink:
        first = run_skilllint(
            checkout, ".", "--format", "sarif", "--fail-on", "warning", stdout=sink
        )
    second = run_skilllint(checkout, ".", "--format", "sarif", "--fail-on", "warning")

    assert first.returncode == second.returncode == 1
    assert report.read_text(encoding="utf-8") == second.stdout
    log = json.loads(second.stdout)
    assert log["version"] == "2.1.0"
    driver = log["runs"][0]["tool"]["driver"]
    assert driver["name"] == "skilllint"
    declared = {rule["id"] for rule in driver["rules"]}
    assert {result["ruleId"] for result in log["runs"][0]["results"]} <= declared
    assert all(
        result["locations"][0]["physicalLocation"]["region"]["startLine"] >= 1
        for result in log["runs"][0]["results"]
    )


def test_documented_sarif_demo_on_the_reference_samples_prints_the_sarif_version():
    completed = run_skilllint(REPO_ROOT, "samples/references", "--format", "sarif", "--exit-zero")

    assert completed.returncode == 0
    assert '"version": "2.1.0"' in completed.stdout
    results = json.loads(completed.stdout)["runs"][0]["results"]
    uris = {r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for r in results}
    assert uris == {"samples/references/report-builder/SKILL.md"}
    assert {r["ruleId"] for r in results} >= {"SL101", "SL104"}


def test_checking_a_sibling_directory_from_another_working_directory_reports_matching_paths(
    checkout,
):
    elsewhere = checkout / "skills" / "pdf-reader"

    text_run = run_skilllint(elsewhere, "../no-frontmatter", "--format", "text")
    json_run = run_skilllint(elsewhere, "../no-frontmatter", "--format", "json")

    text_findings, _ = parse_text(text_run.stdout)
    from_json = json.loads(json_run.stdout)["findings"]
    assert [f["path"] for f in from_json] == [f["path"] for f in text_findings]
    assert from_json[0]["rule"] == "SL001"
    assert from_json[0]["path"].endswith("no-frontmatter/SKILL.md")
    assert "\\" not in from_json[0]["path"]
