from __future__ import annotations

import errno
import os
import re
import stat
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import yaml

from skilllint.refs import Ref, extract_refs

FENCE = "---"
FRONTMATTER_FIRST_LINE = 2
# YAML allows quoted keys, so `"name": x` is the same key as `name: x`.
TOP_LEVEL_KEY = re.compile(r"""(["']?)([^\s"'#:][^"':]*)\1\s*:""")


@dataclass(frozen=True)
class ParseError:
    """A frontmatter problem: the YAML problem text and the file line it points at."""

    message: str
    line: int


@dataclass(frozen=True)
class Skill:
    path: Path
    # Kept for the reference and trigger rules, which read the Markdown body.
    text: str
    # None when the file has no complete frontmatter block.
    frontmatter_end_line: int | None
    frontmatter: dict[str, object] = field(default_factory=dict)
    body_lines: tuple[tuple[int, str], ...] = ()
    parse_error: ParseError | None = None
    # File line of each top-level frontmatter key, for findings that point at a key.
    key_lines: dict[str, int] = field(default_factory=dict)

    @property
    def folder(self) -> Path:
        # A relative "SKILL.md" has an empty parent, so resolve it to get the folder's name.
        return Path(os.path.abspath(self.path)).parent

    @cached_property
    def refs(self) -> list[Ref]:
        """File references found in the body; the reference rules all read the same list."""
        return extract_refs(self)

    def key_line(self, key: str) -> int:
        """File line of a frontmatter key, or 1 when the key is not written in the file."""
        return self.key_lines.get(key, 1)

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
    # Reading a named pipe named SKILL.md would block forever waiting for a writer.
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise OSError(errno.EINVAL, "not a regular file", str(path))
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
        )

    frontmatter, parse_error = _load_frontmatter("\n".join(lines[1:closing_index]))
    return Skill(
        path=path,
        text=text,
        frontmatter_end_line=closing_index + 1,
        frontmatter=frontmatter,
        body_lines=tuple(enumerate(lines[closing_index + 1 :], start=closing_index + 2)),
        parse_error=parse_error,
        key_lines=_locate_keys(lines[1:closing_index]),
    )


def _find_closing_fence(lines: list[str]) -> int | None:
    if not lines or lines[0].rstrip() != FENCE:
        return None
    for index in range(1, len(lines)):
        if lines[index].rstrip() == FENCE:
            return index
    return None


def _locate_keys(frontmatter_lines: list[str]) -> dict[str, int]:
    first_content = next((line for line in frontmatter_lines if line.strip()), "")
    if first_content.lstrip().startswith("{"):
        return _locate_flow_keys("\n".join(frontmatter_lines))
    key_lines: dict[str, int] = {}
    for number, line in enumerate(frontmatter_lines, start=FRONTMATTER_FIRST_LINE):
        found = TOP_LEVEL_KEY.match(line)
        if found:
            key_lines.setdefault(found.group(2).strip(), number)
    return key_lines


def _locate_flow_keys(source: str) -> dict[str, int]:
    """Key lines of a `{a: 1, b: 2}` mapping, which has no keys at the start of a line."""
    try:
        root = yaml.compose(source)
    except (yaml.YAMLError, RecursionError):
        # SL002 reports the broken YAML; there are no keys to locate.
        return {}
    if not isinstance(root, yaml.MappingNode):
        return {}
    key_lines: dict[str, int] = {}
    for key_node, _ in root.value:
        if isinstance(key_node, yaml.ScalarNode):
            key_lines.setdefault(key_node.value, key_node.start_mark.line + FRONTMATTER_FIRST_LINE)
    return key_lines


def _load_frontmatter(source: str) -> tuple[dict[str, object], ParseError | None]:
    try:
        loaded = yaml.safe_load(source)
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        # The mark is relative to the YAML text, which starts on file line 2.
        line = mark.line + FRONTMATTER_FIRST_LINE if mark else FRONTMATTER_FIRST_LINE
        message = getattr(error, "problem", None) or str(error)
        return {}, ParseError(message, line)
    except RecursionError:
        # PyYAML parses flow collections recursively; absurd nesting exhausts the stack.
        return {}, ParseError("nesting is too deep to parse", FRONTMATTER_FIRST_LINE)
    except ValueError as error:
        # PyYAML resolves 2024-13-45 as a timestamp, then fails to construct it with a
        # plain ValueError that carries no position.
        return {}, ParseError(str(error), FRONTMATTER_FIRST_LINE)
    if loaded is None:
        return {}, None
    if not isinstance(loaded, dict):
        return {}, ParseError("expected a mapping of keys to values", FRONTMATTER_FIRST_LINE)
    return loaded, None
