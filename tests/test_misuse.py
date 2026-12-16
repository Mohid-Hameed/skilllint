"""Misuse of `check`: malformed skills, bad arguments and unusable paths must fail cleanly."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from conftest import GOOD_DESCRIPTION, make_skill

from skilllint.cli import main

VALID_SKILL = f"---\nname: good\ndescription: {GOOD_DESCRIPTION}\n---\n"


def test_deeply_nested_flow_sequence_in_frontmatter_is_reported_not_raised(tmp_path, capsys):
    depth = 5000
    nested = "[" * depth + "]" * depth
    skill = make_skill(tmp_path, "nest", f"---\nname: nest\ndescription: d\nextra: {nested}\n---\n")

    exit_code = main(["check", str(skill), "--format", "json"])

    captured = capsys.readouterr()
    assert "Traceback" not in captured.err
    assert exit_code == 1
    rules = {finding["rule"] for finding in json.loads(captured.out)["findings"]}
    assert "SL002" in rules


@pytest.mark.parametrize(
    "frontmatter",
    [
        "name: [a, b]\ndescription: [x]",
        "name: 123\ndescription: 5",
        "name: good\ndescription: {a: b}",
        "name: good\ndescription: 2024-01-01",
        "name: good\ndescription: !!binary aGVsbG8=",
        "1: x\nname: good\ndescription: d",
        "~: x\nname: good\ndescription: d",
        "name: good\ndescription: .nan",
    ],
)
def test_frontmatter_values_of_the_wrong_type_never_crash_any_output_format(
    frontmatter, tmp_path, capsys
):
    skill = make_skill(tmp_path, "good", f"---\n{frontmatter}\n---\n")

    for output_format in ("text", "json", "sarif"):
        exit_code = main(["check", str(skill), "--format", output_format])
        captured = capsys.readouterr()
        assert exit_code in (0, 1), (output_format, captured.err)
        assert captured.err == ""
        if output_format != "text":
            json.loads(captured.out)


@pytest.mark.parametrize("output_format", ["json", "sarif"])
def test_missing_path_prints_no_machine_readable_document(output_format, tmp_path, capsys):
    exit_code = main(["check", str(tmp_path / "nope"), "--format", output_format])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "nope" in captured.err


def test_exit_zero_does_not_hide_an_unreadable_skill_in_machine_output(tmp_path, capsys):
    make_skill(tmp_path, "good", VALID_SKILL)
    make_skill(tmp_path, "binary", "")
    (tmp_path / "binary" / "SKILL.md").write_bytes(b"\xff\xfe\x00bad")

    exit_code = main(["check", str(tmp_path), "--format", "json", "--exit-zero"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "binary" in captured.err
    assert json.loads(captured.out)["summary"]["skills"] == 1


@pytest.mark.parametrize(
    "argv",
    [
        ["check", "--fail-on"],
        ["check", "--fail-on=ERROR"],
        ["check", "--fail-on", ""],
        ["check", "--format=JSON"],
        ["check", "--format", ""],
        ["check", "--exit-zero=yes"],
        ["check", "--fail-on", "warning", "--fail-on", "fatal"],
    ],
)
def test_bad_format_and_threshold_arguments_exit_two_before_reading_any_path(
    argv, tmp_path, capsys
):
    make_skill(tmp_path, "good", VALID_SKILL)

    with pytest.raises(SystemExit) as exit_info:
        main([*argv, str(tmp_path)])

    captured = capsys.readouterr()
    assert exit_info.value.code == 2
    assert captured.out == ""
    assert "usage:" in captured.err


def test_path_containing_a_nul_character_is_a_usage_error_not_a_traceback(capsys):
    exit_code = main(["check", "bad\0path"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert captured.err.startswith("skilllint:")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_named_pipe_called_skill_md_does_not_hang_the_run(tmp_path):
    os.mkfifo(tmp_path / "SKILL.md")

    try:
        completed = subprocess.run(
            [sys.executable, "-m", "skilllint", "check", str(tmp_path)],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("skilllint blocked forever reading a named pipe called SKILL.md")

    assert completed.returncode == 2
    assert "Traceback" not in completed.stderr
    assert "SKILL.md" in completed.stderr
