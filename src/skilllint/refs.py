from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import unquote, urlsplit

if TYPE_CHECKING:
    from skilllint.skill import Skill

KNOWN_EXTENSIONS = (
    ".py",
    ".sh",
    ".js",
    ".ts",
    ".md",
    ".json",
    ".yaml",
    ".yml",
    ".txt",
    ".csv",
    ".html",
)
# Brackets or parentheses left after trimming mean the token is Markdown or code syntax.
UNSAFE_CHARACTERS = frozenset("*?{}<>$[]()")

# Matching starts at "](" so the link text, which may hold a nested image, is never
# scanned. The target excludes "(" and "[" so a long run of unclosed links fails fast
# instead of rescanning the rest of the line from every "](". An optional <...> wrapper
# and an optional "title" are both legal in a Markdown link target.
LINK = re.compile(r"""\]\(\s*(?:<([^<>]+)>|<?([^()\[\s>]+)>?)(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)""")
# A quoted string holding whitespace is one path with spaces, so it is not split into words.
WORD = re.compile(r"""(?<!\S)(["'])([^"']*\s[^"']*)\1(?!\S)|\S+""")
CODE_SPAN = re.compile(r"(`+)(.+?)(?<!`)\1(?!`)")
# Any indentation is accepted because fences nested in list items are indented further.
# A backtick fence cannot have a backtick later on its line, or it is an inline span.
OPENING_FENCE = re.compile(r"^\s*(`{3,}(?=[^`]*$)|~{3,})")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
# Leading dots are kept so that `../x.py` is not mistaken for `/x.py`.
LEADING_PUNCTUATION = "\"'`(["
TRAILING_PUNCTUATION = "\"'`.,;:)]"


@dataclass(frozen=True)
class Ref:
    path: str
    line: int
    kind: str  # "link", "code" or "fence"


def extract_refs(skill: Skill) -> list[Ref]:
    """Collect file path candidates from the body, in file order."""
    refs: list[Ref] = []
    open_fence: str | None = None
    for number, text in skill.body_lines:
        if open_fence is None:
            opening = OPENING_FENCE.match(text)
            if opening:
                open_fence = opening.group(1)
                continue
            refs.extend(_link_refs(text, number))
            refs.extend(_code_span_refs(text, number))
        elif _closes_fence(text, open_fence):
            open_fence = None
        else:
            refs.extend(_fence_refs(text, number))
    return _without_repeats(refs)


def _without_repeats(refs: list[Ref]) -> list[Ref]:
    # `[`scripts/a.py`](scripts/a.py)` names one file in a link and in code; one finding is enough.
    linked = {(ref.path, ref.line) for ref in refs if ref.kind == "link"}
    return [ref for ref in refs if ref.kind == "link" or (ref.path, ref.line) not in linked]


def _closes_fence(text: str, opener: str) -> bool:
    stripped = text.strip()
    # A closing fence uses the same character, is at least as long, and has no info string.
    return len(stripped) >= len(opener) and set(stripped) == {opener[0]}


def _link_refs(text: str, number: int) -> list[Ref]:
    refs = []
    for found in LINK.finditer(text):
        target = found.group(1) or found.group(2)
        if target.startswith("#") or SCHEME.match(target):
            continue
        # %20 is how a link spells a space, so decode to get the real file name.
        target = unquote(target.split("#", 1)[0].split("?", 1)[0])
        if target:
            refs.append(Ref(target, number, "link"))
    return refs


def _code_span_refs(text: str, number: int) -> list[Ref]:
    # Spans such as `python scripts/convert.py` hold a command, so each word is tested.
    return [
        Ref(candidate, number, "code")
        for found in CODE_SPAN.finditer(text)
        for candidate in _path_candidates(found.group(2))
    ]


def _fence_refs(text: str, number: int) -> list[Ref]:
    return [Ref(candidate, number, "fence") for candidate in _path_candidates(text)]


def _path_candidates(text: str) -> list[str]:
    candidates = []
    for word in WORD.finditer(text):
        quoted = word.group(2)
        if quoted is not None:
            candidate = quoted.strip()
        else:
            candidate = word.group().lstrip(LEADING_PUNCTUATION).rstrip(TRAILING_PUNCTUATION)
        if _looks_like_relative_path(candidate):
            candidates.append(candidate)
    return candidates


def _looks_like_relative_path(token: str) -> bool:
    if not token or token.startswith("-") or UNSAFE_CHARACTERS & set(token):
        return False
    if SCHEME.match(token) or urlsplit(token).netloc:
        return False
    return "/" in token or token.endswith(KNOWN_EXTENSIONS)
