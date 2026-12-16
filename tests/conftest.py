from __future__ import annotations

from pathlib import Path

from skilllint.findings import Finding
from skilllint.rules import run_rules
from skilllint.skill import parse_skill

# Long enough, specific enough and with a trigger clause, so fixtures that test other rules
# do not also collect SL201-SL203 findings.
GOOD_DESCRIPTION = "Converts files between formats. Use when the user asks for a conversion."
# Skills in one run need unrelated descriptions, or SL204 adds findings to the expected output.
ROOMS_DESCRIPTION = (
    "Books meeting rooms and sends calendar invites. Use when the user plans a meeting."
)
PDF_READER_DESCRIPTION = (
    "Extract text and tables from PDF files. Use when the user asks to read a PDF."
)


def make_skill(tmp_path: Path, folder: str, text: str, files: dict[str, str] | None = None) -> Path:
    """Write `folder/SKILL.md` plus any extra bundled files; return the SKILL.md path."""
    skill_dir = tmp_path / folder
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_path = skill_dir / "SKILL.md"
    skill_path.write_text(text, encoding="utf-8")
    for relative_name, content in (files or {}).items():
        extra = skill_dir / relative_name
        extra.parent.mkdir(parents=True, exist_ok=True)
        extra.write_text(content, encoding="utf-8")
    return skill_path


def findings_for(tmp_path: Path, text: str, folder: str = "good") -> list[Finding]:
    """Lint one skill whose SKILL.md holds `text`."""
    return run_rules([parse_skill(make_skill(tmp_path, folder, text))])


def overlap_findings(tmp_path: Path, descriptions: dict[str, str]) -> list[Finding]:
    """SL204 findings for one skill per `folder: description` entry."""
    skills = [
        parse_skill(
            make_skill(tmp_path, folder, f"---\nname: {folder}\ndescription: {text}\n---\n# X\n")
        )
        for folder, text in descriptions.items()
    ]
    return [f for f in run_rules(skills) if f.rule_id == "SL204"]
