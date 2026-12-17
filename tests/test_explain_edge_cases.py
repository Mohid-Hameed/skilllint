import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from skilllint.cli import main
from skilllint.rules import all_rules

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RULE_LINE = re.compile(r"^SL\d{3} [a-z0-9]+(?:-[a-z0-9]+)* (?:error|warning|info) \S")


def run_skilllint(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "skilllint", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_every_rule_line_has_four_fields_and_every_text_field_is_one_clean_line(capsys):
    assert main(["rules"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == len(all_rules())
    for line in lines:
        assert RULE_LINE.match(line), line
    for registered in all_rules():
        for field in (registered.slug, registered.summary, registered.rationale, registered.fix):
            assert field == field.strip(), registered.id
            assert "\n" not in field, registered.id


@pytest.mark.parametrize("registered", all_rules(), ids=lambda registered: registered.id)
def test_explain_prints_the_full_entry_for_every_registered_rule(registered, capsys):
    assert main(["explain", registered.id]) == 0
    out = capsys.readouterr().out
    header = f"{registered.id} {registered.slug} ({registered.severity.value})"
    assert out.splitlines()[0] == header
    sections = out.split("\n\n")
    assert sections[1] == registered.summary
    assert sections[2] == f"Why it matters: {registered.rationale}"
    assert sections[3].rstrip("\n") == f"How to fix: {registered.fix}"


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
        "SL999",
    ],
)
def test_explain_rejects_ids_that_are_not_exactly_a_registered_rule(rule_id, capsys):
    assert main(["explain", rule_id]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "unknown rule" in captured.err


@pytest.mark.parametrize(
    "argv", [["rules", "SL204"], ["explain", "SL204", "SL203"], ["explain", "--bogus", "SL204"]]
)
def test_extra_arguments_to_rules_and_explain_are_usage_errors(argv, capsys):
    with pytest.raises(SystemExit) as raised:
        main(argv)
    assert raised.value.code == 2
    assert capsys.readouterr().out == ""


def test_rules_and_explain_ignore_a_config_in_the_working_directory(tmp_path, monkeypatch, capsys):
    assert main(["rules"]) == 0
    baseline_rules = capsys.readouterr().out
    assert main(["explain", "SL104"]) == 0
    baseline_explain = capsys.readouterr().out

    (tmp_path / ".skilllint.toml").write_text(
        'disable = ["SL104", "SL204"]\n[severity]\nSL203 = "error"\nSL104 = "error"\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    assert main(["rules"]) == 0
    assert capsys.readouterr().out == baseline_rules
    assert main(["explain", "SL104"]) == 0
    assert capsys.readouterr().out == baseline_explain
    assert baseline_explain.startswith("SL104 unreferenced-file (info)")

    (tmp_path / ".skilllint.toml").write_text("disable = [not toml", encoding="utf-8")
    assert main(["rules"]) == 0
    assert capsys.readouterr().out == baseline_rules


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


def test_precommit_hook_file_defines_the_documented_hook():
    document = yaml.safe_load((PROJECT_ROOT / ".pre-commit-hooks.yaml").read_text("utf-8"))
    assert isinstance(document, list) and len(document) == 1
    hook = document[0]
    assert hook["id"] == "skilllint"
    assert hook["entry"] == "skilllint check"
    assert hook["language"] == "python"
    assert hook["pass_filenames"] is False
    assert hook["args"] == ["."]
    assert hook["name"].strip()

    pattern = re.compile(hook["files"])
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


def test_installed_command_prints_the_explanation_and_exit_codes(tmp_path):
    known = run_skilllint(tmp_path, "explain", "SL204")
    assert known.returncode == 0
    assert "SL204 trigger-overlap (warning)" in known.stdout
    assert known.stdout.endswith("\n") and not known.stdout.endswith("\n\n")

    listing = run_skilllint(tmp_path, "rules")
    assert listing.returncode == 0
    assert listing.stdout.endswith("\n") and not listing.stdout.endswith("\n\n")
    assert len(listing.stdout.splitlines()) == len(all_rules())

    unknown = run_skilllint(tmp_path, "explain", "SL000")
    assert unknown.returncode == 2
    assert unknown.stdout == ""
    assert "SL000" in unknown.stderr
