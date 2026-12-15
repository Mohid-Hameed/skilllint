from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

FENCE = "---"
FRONTMATTER_FIRST_LINE = 2


@dataclass(frozen=True)
class ParseError:
    """A frontmatter problem: the YAML problem text and the file line it points at."""

    message: str
    line: int


@dataclass(frozen=True)
class Skill:
    path: Path
    text: str
    # None when the file has no complete frontmatter block.
    frontmatter_end_line: int | None
    frontmatter: dict = field(default_factory=dict)
    body_lines: tuple[tuple[int, str], ...] = ()
    parse_error: ParseError | None = None
    # The file opens with `---` but no closing fence follows.
    frontmatter_unclosed: bool = False

    @property
    def folder(self) -> Path:
        # A relative "SKILL.md" has an empty parent, so resolve it to get the folder's name.
        return Path(os.path.abspath(self.path)).parent

    @property
    def has_frontmatter(self) -> bool:
        return self.frontmatter_end_line is not None


def split_lines(text: str) -> list[str]:
    """Split on LF and CRLF only, matching how editors number lines.

    str.splitlines() also breaks on form feed and U+2028, which would shift every
    later line number.
    """
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    if lines[-1] == "":
        lines.pop()
    return lines


def parse_skill(path: Path) -> Skill:
    # utf-8-sig drops a leading BOM, which would otherwise hide the opening fence.
    text = path.read_text(encoding="utf-8-sig")
    lines = split_lines(text)
    closing_index = _find_closing_fence(lines)
    if closing_index is None:
        return Skill(
            path=path,
            text=text,
            frontmatter_end_line=None,
            body_lines=tuple(enumerate(lines, start=1)),
            frontmatter_unclosed=bool(lines) and lines[0].rstrip() == FENCE,
        )

    frontmatter, parse_error = _load_frontmatter("\n".join(lines[1:closing_index]))
    return Skill(
        path=path,
        text=text,
        frontmatter_end_line=closing_index + 1,
        frontmatter=frontmatter,
        body_lines=tuple(enumerate(lines[closing_index + 1 :], start=closing_index + 2)),
        parse_error=parse_error,
    )


def _find_closing_fence(lines: list[str]) -> int | None:
    if not lines or lines[0].rstrip() != FENCE:
        return None
    for index in range(1, len(lines)):
        if lines[index].rstrip() == FENCE:
            return index
    return None


def _load_frontmatter(source: str) -> tuple[dict, ParseError | None]:
    try:
        loaded = yaml.safe_load(source)
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        # The mark is relative to the YAML text, which starts on file line 2.
        line = mark.line + FRONTMATTER_FIRST_LINE if mark else FRONTMATTER_FIRST_LINE
        message = getattr(error, "problem", None) or str(error)
        return {}, ParseError(message, line)
    except ValueError as error:
        # PyYAML resolves 2024-13-45 as a timestamp, then fails to construct it with a
        # plain ValueError that carries no position.
        return {}, ParseError(str(error), FRONTMATTER_FIRST_LINE)
    if loaded is None:
        return {}, None
    if not isinstance(loaded, dict):
        return {}, ParseError("expected a mapping of keys to values", FRONTMATTER_FIRST_LINE)
    return loaded, None
