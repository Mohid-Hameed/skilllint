import pytest

from skilllint.cli import main


def test_version_flag_prints_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert "skilllint 0.1.0" in capsys.readouterr().out


def test_check_prints_empty_summary(capsys, tmp_path):
    assert main(["check", str(tmp_path)]) == 0
    assert capsys.readouterr().out.strip() == "Checked 0 skills: 0 errors, 0 warnings"
