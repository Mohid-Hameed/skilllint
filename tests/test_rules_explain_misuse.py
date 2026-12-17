"""Misuse of the rules/explain commands and of check arguments: clean errors, never a trace."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from conftest import GOOD_DESCRIPTION, make_skill

from skilllint.cli import main, run
from skilllint.findings import Severity
from skilllint.rules import RULES, SET_RULES, rule, set_rule

VALID_SKILL = f"---\nname: good\ndescription: {GOOD_DESCRIPTION}\n---\n"


def run_skilllint(*args: str | bytes, timeout: float = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "skilllint", *args],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=timeout,
        check=False,
    )


@pytest.mark.parametrize(
    "argv",
    [[], ["frobnicate"], ["rules", "--format", "json"], ["explain", "SL204", "--config", "x"]],
)
def test_missing_unknown_or_misplaced_arguments_exit_two_with_no_stdout(argv, capsys):
    with pytest.raises(SystemExit) as raised:
        main(argv)
    assert raised.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "usage:" in captured.err


@pytest.mark.parametrize("rule_id", ["ſl204", "SL204\n", " SL204", "SL204\0", "ǅL204"])
def test_explain_does_not_fold_lookalike_characters_into_a_rule_id(rule_id, capsys):
    assert main(["explain", rule_id]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "unknown rule" in captured.err


def test_explain_with_undecodable_argument_bytes_is_a_clean_unknown_rule_error():
    completed = run_skilllint("explain", b"SL\xff\xfe")

    assert completed.returncode == 2
    assert completed.stdout == b""
    assert b"Traceback" not in completed.stderr
    assert b"unknown rule" in completed.stderr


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


def test_rules_and_explain_output_survives_an_ascii_only_terminal():
    environment = {**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"}
    for argv in (["rules"], ["explain", "SL204"]):
        completed = subprocess.run(
            [sys.executable, "-m", "skilllint", *argv],
            capture_output=True,
            env=environment,
            stdin=subprocess.DEVNULL,
            timeout=30,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        assert b"Traceback" not in completed.stderr


def test_console_entry_point_ends_quietly_when_the_output_pipe_closes():
    process = subprocess.Popen(
        [sys.executable, "-c", "from skilllint.cli import run; run()", "rules"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
    )
    process.stdout.close()
    stderr = process.stderr.read()
    process.stderr.close()
    process.wait(timeout=30)

    assert b"BrokenPipeError" not in stderr
    assert b"Traceback" not in stderr


def test_empty_string_path_is_an_error_not_a_silent_check_of_the_working_directory(
    tmp_path, monkeypatch, capsys
):
    make_skill(tmp_path, "good", VALID_SKILL)
    monkeypatch.chdir(tmp_path)

    exit_code = main(["check", ""])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert captured.err.startswith("skilllint:")


def test_yaml_alias_bomb_in_name_does_not_flood_the_report(tmp_path):
    levels = [f"l{depth}: &l{depth} [{', '.join([f'*l{depth - 1}'] * 9)}]" for depth in range(1, 7)]
    frontmatter = "\n".join(["l0: &l0 [x, x, x, x, x, x, x, x, x]", *levels, "name: *l6"])
    skill = make_skill(
        tmp_path, "bomb", f"---\n{frontmatter}\ndescription: {GOOD_DESCRIPTION}\n---\n"
    )

    completed = run_skilllint("check", str(skill), timeout=60)

    assert b"Traceback" not in completed.stderr
    assert len(completed.stdout) < 100_000


def test_run_exits_one_with_stdout_redirected_when_the_pipe_is_broken(monkeypatch):
    def broken_main():
        raise BrokenPipeError

    redirected = []
    monkeypatch.setattr("skilllint.cli.main", broken_main)
    monkeypatch.setattr("skilllint.cli.os.dup2", lambda source, target: redirected.append(target))

    with pytest.raises(SystemExit) as raised:
        run()

    assert raised.value.code == 1
    assert len(redirected) == 1


@pytest.mark.parametrize("name_value", ["[a, b]", "{a: 1}"])
def test_collection_name_is_one_sl005_finding_and_no_sl006(name_value, tmp_path, capsys):
    skill = make_skill(
        tmp_path,
        "listed",
        f"---\nname: {name_value}\ndescription: {GOOD_DESCRIPTION}\n---\n",
    )

    main(["check", str(skill), "--format", "json"])

    findings = json.loads(capsys.readouterr().out)["findings"]
    name_findings = [finding for finding in findings if finding["rule"] in {"SL005", "SL006"}]
    assert [
        (finding["rule"], finding["line"], finding["message"]) for finding in name_findings
    ] == [("SL005", 2, "name must be a string, not a list or mapping")]
