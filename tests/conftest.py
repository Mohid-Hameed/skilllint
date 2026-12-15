from __future__ import annotations

from pathlib import Path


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
