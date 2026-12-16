"""Unusable or hostile configuration files must end in a clear exit-2 message."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from conftest import GOOD_DESCRIPTION, make_skill

from skilllint.cli import main
from skilllint.config import CONFIG_NAME

VALID_SKILL = f"---\nname: good\ndescription: {GOOD_DESCRIPTION}\n---\n# Good\n"


def assert_clean_usage_error(code: int, captured, needle: str) -> None:
    assert code == 2
    assert needle in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_deeply_nested_array_in_config_is_a_usage_error_not_a_crash(tmp_path, capsys):
    make_skill(tmp_path, "good", VALID_SKILL)
    config = tmp_path / "deep.toml"
    config.write_text("disable = " + "[" * 100_000 + "]" * 100_000 + "\n", encoding="utf-8")

    code = main(["check", str(tmp_path / "good"), "--config", str(config)])

    assert_clean_usage_error(code, capsys.readouterr(), "deep.toml")


def test_config_that_is_a_directory_is_a_usage_error(tmp_path, capsys):
    make_skill(tmp_path, "good", VALID_SKILL)

    code = main(["check", str(tmp_path / "good"), "--config", str(tmp_path)])

    assert_clean_usage_error(code, capsys.readouterr(), "cannot read config")


def test_config_with_invalid_utf8_names_the_file(tmp_path, capsys):
    make_skill(tmp_path, "good", VALID_SKILL)
    config = tmp_path / "latin.toml"
    config.write_bytes(b'disable = ["\xff"]\n')

    code = main(["check", str(tmp_path / "good"), "--config", str(config)])

    assert_clean_usage_error(code, capsys.readouterr(), "latin.toml")


def test_config_with_a_nul_byte_is_a_usage_error(tmp_path, capsys):
    make_skill(tmp_path, "good", VALID_SKILL)
    config = tmp_path / "nul.toml"
    config.write_bytes(b"disable = []\x00\n")

    code = main(["check", str(tmp_path / "good"), "--config", str(config)])

    assert_clean_usage_error(code, capsys.readouterr(), "nul.toml")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_config_that_is_a_named_pipe_does_not_hang(tmp_path):
    make_skill(tmp_path, "good", VALID_SKILL)
    pipe = tmp_path / "pipe.toml"
    os.mkfifo(pipe)

    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "skilllint",
                "check",
                str(tmp_path / "good"),
                "--config",
                str(pipe),
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("skilllint blocked forever opening a named pipe given as --config")

    assert completed.returncode == 2
    assert "Traceback" not in completed.stderr
    assert "pipe.toml" in completed.stderr


def test_unreadable_discovered_config_is_a_usage_error(tmp_path, capsys):
    make_skill(tmp_path, "good", VALID_SKILL)
    config = tmp_path / CONFIG_NAME
    config.write_text("disable = []\n", encoding="utf-8")
    config.chmod(0)
    if os.access(config, os.R_OK):
        pytest.skip("permissions are not enforced for this user")

    code = main(["check", str(tmp_path)])

    assert_clean_usage_error(code, capsys.readouterr(), "cannot read config")


def test_severity_subtable_is_rejected_with_the_rule_id(tmp_path, capsys):
    make_skill(tmp_path, "good", VALID_SKILL)
    config = tmp_path / CONFIG_NAME
    config.write_text('[severity.SL001]\nlevel = "info"\n', encoding="utf-8")

    code = main(["check", str(tmp_path)])

    assert_clean_usage_error(code, capsys.readouterr(), "SL001")


def test_invalid_config_is_reported_even_with_exit_zero_and_machine_formats(tmp_path, capsys):
    make_skill(tmp_path, "good", VALID_SKILL)
    (tmp_path / CONFIG_NAME).write_text('disable = ["SL999"]\n', encoding="utf-8")

    for output_format in ("json", "sarif"):
        code = main(["check", str(tmp_path), "--format", output_format, "--exit-zero"])
        assert_clean_usage_error(code, capsys.readouterr(), "SL999")
