from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import GOOD_DESCRIPTION, PDF_READER_DESCRIPTION, ROOMS_DESCRIPTION, make_skill

from skilllint.cli import main
from skilllint.findings import Severity
from skilllint.rules import RULES, SET_RULES, all_rules, rule, set_rule

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RULE_LINE = re.compile(r"^SL\d{3} [a-z0-9]+(?:-[a-z0-9]+)* (?:error|warning|info) \S")
FINDING_LINE = re.compile(r"^.+:\d+: (error|warning|info) (SL\d{3}) ")
SARIF_LEVELS = {"error": "error", "warning": "warning", "info": "note"}


def run_in(cwd: Path, *args: str) -> SimpleNamespace:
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


def run_subprocess(
    *args: str | bytes, env: dict[str, str] | None = None, cwd: Path | None = None
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-m", "skilllint", *args],
        cwd=cwd,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        env=env,
        timeout=30,
        check=False,
    )


def skill_text(name: str, description: str, body: str = "# Skill\n", extra: str = "") -> str:
    return f"---\nname: {name}\ndescription: {description}\n{extra}---\n{body}"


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


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    write_messy_checkout(tmp_path)
    return tmp_path


def listed_rules(cwd: Path) -> dict[str, tuple[str, str, str]]:
    listing = run_in(cwd, "rules")
    assert listing.returncode == 0
    parsed = {}
    for line in listing.stdout.splitlines():
        rule_id, slug, severity, summary = line.split(" ", 3)
        parsed[rule_id] = (slug, severity, summary)
    return parsed


def test_rules_prints_one_well_formed_line_per_rule_in_id_order(capsys):
    assert main(["rules"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == len(RULES) + len(SET_RULES)
    assert lines[0] == (
        "SL001 missing-frontmatter error No YAML frontmatter, or the closing --- is missing"
    )
    assert "SL204 trigger-overlap warning description overlaps with another skill's" in lines
    assert all(RULE_LINE.match(line) for line in lines)
    assert [line.split()[0] for line in lines] == sorted(line.split()[0] for line in lines)


def test_explain_prints_the_full_entry_for_sl204(capsys):
    assert main(["explain", "SL204"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("SL204 trigger-overlap (warning)\n")
    assert "description overlaps with another skill's" in out
    assert "Why it matters:" in out
    assert "How to fix:" in out


@pytest.mark.parametrize("registered", all_rules(), ids=lambda registered: registered.id)
def test_explain_prints_every_registered_rule_as_header_summary_rationale_fix(registered, capsys):
    assert main(["explain", registered.id]) == 0
    out = capsys.readouterr().out
    header = f"{registered.id} {registered.slug} ({registered.severity.value})"
    assert out.splitlines()[0] == header
    sections = out.split("\n\n")
    assert sections[1] == registered.summary
    assert sections[2] == f"Why it matters: {registered.rationale}"
    assert sections[3].rstrip("\n") == f"How to fix: {registered.fix}"


def test_explain_accepts_a_lowercase_id(capsys):
    assert main(["explain", "sl003"]) == 0
    assert capsys.readouterr().out.startswith("SL003 missing-name (error)")


def test_explain_unknown_id_exits_two_and_names_it(capsys):
    assert main(["explain", "SL999"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "unknown rule SL999" in captured.err


@pytest.mark.parametrize(
    "rule_id",
    [
        "",
        "SL",
        "SL20",
        "SL0204",
        "SL2040",
        "SL204x",
        "SL 204",
        "SL-204",
        "204",
        "SL２０４",
        "ſl204",
        "SL204\n",
        " SL204",
        "SL204\0",
        "ǅL204",
    ],
)
def test_explain_rejects_ids_that_are_not_exactly_a_registered_rule(rule_id, capsys):
    assert main(["explain", rule_id]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "unknown rule" in captured.err


def test_explain_with_undecodable_argument_bytes_is_a_clean_unknown_rule_error():
    completed = run_subprocess("explain", b"SL\xff\xfe")

    assert completed.returncode == 2
    assert completed.stdout == b""
    assert b"Traceback" not in completed.stderr
    assert b"unknown rule" in completed.stderr


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["frobnicate"],
        ["explain"],
        ["rules", "SL204"],
        ["rules", "--format", "json"],
        ["explain", "SL204", "SL203"],
        ["explain", "--bogus", "SL204"],
        ["explain", "SL204", "--config", "x"],
    ],
)
def test_missing_unknown_or_extra_arguments_exit_two_with_a_usage_message(argv, capsys):
    with pytest.raises(SystemExit) as raised:
        main(argv)
    assert raised.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "usage:" in captured.err


def test_installed_command_prints_the_explanation_and_exit_codes(tmp_path):
    known = run_subprocess("explain", "SL204", cwd=tmp_path)
    assert known.returncode == 0
    assert b"SL204 trigger-overlap (warning)" in known.stdout
    assert known.stdout.endswith(b"\n") and not known.stdout.endswith(b"\n\n")

    listing = run_subprocess("rules", cwd=tmp_path)
    assert listing.returncode == 0
    assert listing.stdout.endswith(b"\n") and not listing.stdout.endswith(b"\n\n")
    assert len(listing.stdout.splitlines()) == len(all_rules())

    unknown = run_subprocess("explain", "SL000", cwd=tmp_path)
    assert unknown.returncode == 2
    assert unknown.stdout == b""
    assert b"SL000" in unknown.stderr


def test_rules_and_explain_output_survives_an_ascii_only_terminal():
    environment = {**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"}
    for argv in (["rules"], ["explain", "SL204"]):
        completed = run_subprocess(*argv, env=environment)
        assert completed.returncode == 0, completed.stderr
        assert b"Traceback" not in completed.stderr


def test_every_rule_has_one_line_slug_summary_rationale_and_fix():
    rules = all_rules()
    assert rules
    for registered in rules:
        for field in (registered.slug, registered.summary, registered.rationale, registered.fix):
            assert field.strip(), registered.id
            assert field == field.strip(), registered.id
            assert "\n" not in field, registered.id


def test_rule_ids_and_slugs_are_unique():
    rules = all_rules()
    assert len({registered.id for registered in rules}) == len(rules)
    assert len({registered.slug for registered in rules}) == len(rules)
    assert not RULES.keys() & SET_RULES.keys()


def test_registering_an_id_twice_is_refused_across_both_kinds_and_keeps_the_original():
    original = RULES["SL001"]
    original_set_rule = SET_RULES["SL204"]

    with pytest.raises(ValueError, match="SL001"):
        rule("SL001", "other-slug", Severity.INFO, "s", "r", "f")(lambda skill: [])
    with pytest.raises(ValueError, match="SL204"):
        rule("SL204", "other-slug", Severity.INFO, "s", "r", "f")(lambda skill: [])
    with pytest.raises(ValueError, match="SL001"):
        set_rule("SL001", "other-slug", Severity.INFO, "s", "r", "f")(lambda skills: [])

    assert RULES["SL001"] is original
    assert SET_RULES["SL204"] is original_set_rule
    assert "SL204" not in RULES


def test_readme_rule_table_matches_the_rules_command(capsys):
    assert main(["rules"]) == 0
    expected = [tuple(line.split(" ", 3)) for line in capsys.readouterr().out.splitlines()]
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    table = [
        tuple(cell.strip() for cell in line.strip().strip("|").split(" | "))
        for line in readme.splitlines()
        if re.match(r"\| SL\d{3} \|", line)
    ]
    assert table == expected


def test_rules_and_explain_ignore_a_config_in_the_working_directory(tmp_path):
    baseline_rules = run_in(tmp_path, "rules").stdout
    baseline_explain = run_in(tmp_path, "explain", "SL104").stdout

    (tmp_path / ".skilllint.toml").write_text(
        'disable = ["SL104", "SL204"]\n[severity]\nSL203 = "error"\nSL104 = "error"\n',
        encoding="utf-8",
    )
    assert run_in(tmp_path, "rules").stdout == baseline_rules
    assert run_in(tmp_path, "explain", "SL104").stdout == baseline_explain
    assert baseline_explain.startswith("SL104 unreferenced-file (info)")

    (tmp_path / ".skilllint.toml").write_text("disable = [not toml", encoding="utf-8")
    broken = run_in(tmp_path, "rules")
    assert broken.returncode == 0
    assert broken.stdout == baseline_rules


def test_every_rule_id_in_a_real_report_can_be_explained_with_its_reported_severity(checkout):
    report = run_in(checkout, "check", ".", "--fail-on", "never")
    assert report.returncode == 0
    matches = [FINDING_LINE.match(line) for line in report.stdout.splitlines()[:-1]]
    assert all(matches), report.stdout
    severity_by_rule = {match.group(2): match.group(1) for match in matches}
    assert len(severity_by_rule) >= 12, report.stdout

    catalogue = listed_rules(checkout)
    for rule_id, severity in severity_by_rule.items():
        explained = run_in(checkout, "explain", rule_id)
        assert explained.returncode == 0, rule_id
        slug = catalogue[rule_id][0]
        assert explained.stdout.startswith(f"{rule_id} {slug} ({severity})\n"), rule_id


def test_sarif_rule_catalogue_and_levels_match_the_rules_command(checkout):
    catalogue = listed_rules(checkout)
    sarif = json.loads(run_in(checkout, "check", ".", "--format", "sarif").stdout)
    driver = sarif["runs"][0]["tool"]["driver"]
    assert {
        sarif_rule["id"]: (sarif_rule["name"], sarif_rule["shortDescription"]["text"])
        for sarif_rule in driver["rules"]
    } == {rule_id: (slug, summary) for rule_id, (slug, _, summary) in catalogue.items()}

    results = sarif["runs"][0]["results"]
    assert results
    for result in results:
        assert result["level"] == SARIF_LEVELS[catalogue[result["ruleId"]][1]], result["ruleId"]


def test_config_changes_reported_severity_but_not_what_rules_and_explain_print(checkout):
    before = listed_rules(checkout)
    explained_before = run_in(checkout, "explain", "SL104").stdout
    (checkout / ".skilllint.toml").write_text('[severity]\nSL104 = "error"\n', encoding="utf-8")

    report = json.loads(run_in(checkout, "check", ".", "--format", "json").stdout)
    unreferenced = [finding for finding in report["findings"] if finding["rule"] == "SL104"]
    assert unreferenced
    assert {finding["severity"] for finding in unreferenced} == {"error"}

    assert listed_rules(checkout) == before
    assert run_in(checkout, "explain", "SL104").stdout == explained_before
    assert explained_before.startswith("SL104 unreferenced-file (info)\n")


def test_rules_and_explain_work_from_inside_a_skill_folder(checkout):
    folder = checkout / "skills" / "bare"
    assert run_in(folder, "rules").stdout == run_in(checkout, "rules").stdout
    explained = run_in(folder, "explain", "sl101")
    assert explained.returncode == 0
    assert explained.stdout.startswith("SL101 missing-file (error)\n")
