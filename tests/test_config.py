import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import GOOD_DESCRIPTION, make_skill

from skilllint.cli import main
from skilllint.config import CONFIG_NAME, ConfigError, find_config, load_config
from skilllint.findings import Severity

NO_FRONTMATTER = "# Notes\n"
VALID_SKILL = f"---\nname: good\ndescription: {GOOD_DESCRIPTION}\n---\n# Good\n"


def write_config(directory: Path, text: str) -> Path:
    path = directory / CONFIG_NAME
    path.write_text(text, encoding="utf-8")
    return path


def reported(capsys, *args: str) -> tuple[int, dict[str, str]]:
    """Exit code and {rule id: severity} from a JSON run."""
    code = main(["check", "--format", "json", *args])
    document = json.loads(capsys.readouterr().out)
    return code, {item["rule"]: item["severity"] for item in document["findings"]}


def test_load_config_reads_disable_and_severity(tmp_path):
    path = write_config(tmp_path, 'disable = ["SL203"]\n[severity]\nSL104 = "warning"\n')

    config = load_config(path)

    assert config.disabled == {"SL203"}
    assert config.severities == {"SL104": Severity.WARNING}


def test_empty_config_changes_nothing(tmp_path):
    config = load_config(write_config(tmp_path, ""))

    assert config.disabled == frozenset()
    assert config.severities == {}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('disable = ["SL999"]\n', "unknown rule ID 'SL999'"),
        ('[severity]\nSL999 = "error"\n', "unknown rule ID 'SL999'"),
        ('[severity]\nSL001 = "fatal"\n', "must be one of error, warning, info"),
        ("[severity]\nSL001 = 3\n", "must be one of error, warning, info"),
        ('disable = "SL001"\n', "'disable' must be a list"),
        ("disable = [1]\n", "'disable' must be a list"),
        ('severity = "error"\n', "'severity' must be a table"),
        ("disabled = []\n", "unknown key 'disabled'"),
        ("disable = [\n", "invalid config"),
    ],
)
def test_invalid_config_raises_a_clear_error(tmp_path, text, message):
    with pytest.raises(ConfigError, match=message):
        load_config(write_config(tmp_path, text))


def test_find_config_walks_up_from_a_checked_directory(tmp_path):
    config_path = write_config(tmp_path, "")
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)

    assert find_config([nested]) == config_path


def test_find_config_starts_from_the_parent_of_a_file(tmp_path):
    skill_file = make_skill(tmp_path, "inner", NO_FRONTMATTER)
    config_path = write_config(tmp_path / "inner", "")
    write_config(tmp_path, 'disable = ["SL001"]\n')

    assert find_config([skill_file]) == config_path


def test_find_config_prefers_the_nearest_file(tmp_path):
    write_config(tmp_path, 'disable = ["SL001"]\n')
    inner = tmp_path / "inner"
    inner.mkdir()
    nearest = write_config(inner, "")

    assert find_config([inner]) == nearest


def test_find_config_only_looks_at_the_first_path(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    write_config(second, "")

    assert find_config([first, second]) is None


def test_find_config_without_paths_returns_none():
    assert find_config([]) is None


def test_disable_removes_the_rule_from_the_run(tmp_path, capsys):
    make_skill(tmp_path, "notes", NO_FRONTMATTER)
    write_config(tmp_path, 'disable = ["SL001"]\n')

    code, rule_ids = reported(capsys, str(tmp_path))

    assert "SL001" not in rule_ids
    assert code == 0


def test_without_a_config_the_rule_still_fires(tmp_path, capsys):
    make_skill(tmp_path, "notes", NO_FRONTMATTER)

    code, rule_ids = reported(capsys, str(tmp_path))

    assert rule_ids == {"SL001": "error"}
    assert code == 1


def test_severity_override_changes_the_exit_code(tmp_path, capsys):
    make_skill(tmp_path, "notes", NO_FRONTMATTER)
    write_config(tmp_path, '[severity]\nSL001 = "warning"\n')

    code, rule_ids = reported(capsys, str(tmp_path))

    assert rule_ids == {"SL001": "warning"}
    assert code == 0


def test_severity_override_lowered_to_info_still_fails_with_fail_on_info(tmp_path, capsys):
    make_skill(tmp_path, "notes", NO_FRONTMATTER)
    write_config(tmp_path, '[severity]\nSL001 = "info"\n')

    code, rule_ids = reported(capsys, str(tmp_path), "--fail-on", "info")

    assert code == 1
    assert rule_ids == {"SL001": "info"}


def test_severity_override_lowered_to_info_passes_the_default_threshold(tmp_path, capsys):
    make_skill(tmp_path, "notes", NO_FRONTMATTER)
    write_config(tmp_path, '[severity]\nSL001 = "info"\n')

    code, rule_ids = reported(capsys, str(tmp_path))

    assert code == 0
    assert rule_ids == {"SL001": "info"}


def test_rule_ids_in_config_are_case_insensitive(tmp_path, capsys):
    make_skill(tmp_path, "notes", NO_FRONTMATTER)
    write_config(tmp_path, 'disable = ["sl001"]\n')
    assert reported(capsys, str(tmp_path))[1] == {}

    write_config(tmp_path, '[severity]\nsl001 = "info"\n')
    assert reported(capsys, str(tmp_path))[1] == {"SL001": "info"}


def test_config_flag_takes_precedence_over_discovery(tmp_path, capsys):
    make_skill(tmp_path, "notes", NO_FRONTMATTER)
    write_config(tmp_path, 'disable = ["SL001"]\n')
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    explicit = write_config(elsewhere, "")

    _, rule_ids = reported(capsys, str(tmp_path / "notes"), "--config", str(explicit))

    assert rule_ids == {"SL001": "error"}


def test_config_found_in_a_parent_of_the_checked_path(tmp_path, capsys):
    make_skill(tmp_path, "team/notes", NO_FRONTMATTER)
    write_config(tmp_path, 'disable = ["SL001"]\n')

    _, rule_ids = reported(capsys, str(tmp_path / "team"))

    assert rule_ids == {}


def test_unknown_rule_id_in_config_is_a_usage_error(tmp_path, capsys):
    make_skill(tmp_path, "notes", NO_FRONTMATTER)
    write_config(tmp_path, 'disable = ["SL999"]\n')

    code = main(["check", str(tmp_path)])

    captured = capsys.readouterr()
    assert code == 2
    assert "unknown rule ID 'SL999'" in captured.err
    assert CONFIG_NAME in captured.err
    assert captured.out == ""


def test_missing_config_file_is_a_usage_error(tmp_path, capsys):
    make_skill(tmp_path, "notes", NO_FRONTMATTER)

    code = main(["check", str(tmp_path), "--config", str(tmp_path / "absent.toml")])

    captured = capsys.readouterr()
    assert code == 2
    assert "cannot read config" in captured.err
    assert captured.out == ""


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


def test_config_found_beside_a_path_with_spaces_and_unicode(tmp_path, capsys):
    root = tmp_path / "équipe notes"
    make_skill(root, "good", "# no frontmatter\n")
    (root / CONFIG_NAME).write_text('disable = ["SL001"]\n', encoding="utf-8")

    code = main(["check", "--format", "json", str(root)])

    assert code == 0
    assert json.loads(capsys.readouterr().out)["findings"] == []


@pytest.mark.parametrize(
    "config_text",
    ['disable = ["SL001", "SL001"]\n', 'disable = ["SL001"]\n[severity]\nSL001 = "info"\n'],
)
def test_duplicate_or_overlapping_config_entries_are_accepted(tmp_path, capsys, config_text):
    make_skill(tmp_path, "good", "# no frontmatter\n")
    (tmp_path / CONFIG_NAME).write_text(config_text, encoding="utf-8")

    code = main(["check", "--format", "json", str(tmp_path)])

    assert code == 0
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert all(item["rule"] != "SL001" for item in findings)
