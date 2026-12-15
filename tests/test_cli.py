from pathlib import Path

import pytest

from skilllint.cli import main

SAMPLES = Path(__file__).parent.parent / "samples" / "frontmatter"
SL003_MESSAGE = "SL003 frontmatter is missing required field 'name'"


def test_version_flag_prints_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert "skilllint 0.1.0" in capsys.readouterr().out


def test_check_prints_empty_summary(capsys, tmp_path):
    assert main(["check", str(tmp_path)]) == 0
    assert capsys.readouterr().out.strip() == "Checked 0 skills: 0 errors, 0 warnings"


def test_broken_sample_exits_one_and_reports_sl003(capsys):
    assert main(["check", str(SAMPLES)]) == 1
    output = capsys.readouterr().out
    assert SL003_MESSAGE in output
    assert "broken-name" in output
    assert "pdf-tools" not in output
    assert "Checked 2 skills: 1 errors, 0 warnings" in output


def test_exit_zero_still_prints_findings(capsys):
    assert main(["check", str(SAMPLES), "--exit-zero"]) == 0
    assert SL003_MESSAGE in capsys.readouterr().out


def test_valid_sample_exits_zero(capsys):
    assert main(["check", str(SAMPLES / "pdf-tools")]) == 0
    assert capsys.readouterr().out.strip() == "Checked 1 skills: 0 errors, 0 warnings"


def test_missing_path_is_a_usage_error(capsys, tmp_path):
    assert main(["check", str(tmp_path / "nope")]) == 2
    assert "does not exist" in capsys.readouterr().err
