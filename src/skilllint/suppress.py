from __future__ import annotations

import re
import sys
from collections import defaultdict
from collections.abc import Iterable

from skilllint.findings import Finding
from skilllint.refs import CODE_SPAN, OPENING_FENCE, closes_fence
from skilllint.rules import RULES, SET_RULES
from skilllint.skill import Skill

DIRECTIVE = re.compile(
    r"<!--\s*skilllint-disable(?P<next>-next-line)?(?P<ids>(?:\s+[A-Za-z]+\d+)*)\s*-->"
)
# Anything that looks like a directive, so one that fails DIRECTIVE can be reported.
DIRECTIVE_LIKE = re.compile(r"<!--\s*skilllint-disable(?:(?!<!--|-->).)*-->")
# A directive without IDs silences every rule; the sentinel cannot clash with a rule ID.
EVERY_RULE = "*"


def _next_non_blank_numbers(lines: list[tuple[int, str]]) -> list[int | None]:
    """For each index, the line number of the first non-blank line at or after it.

    Built in one backward pass so many directives, or a long run of blank lines,
    never cause repeated scans.
    """
    following: list[int | None] = [None] * (len(lines) + 1)
    for index in range(len(lines) - 1, -1, -1):
        number, text = lines[index]
        following[index] = number if text.strip() else following[index + 1]
    return following


class _Silenced:
    """The rules a skill's comments silence, for the whole file and for single lines."""

    def __init__(self, skill: Skill) -> None:
        self.whole_file: set[str] = set()
        self.by_line: defaultdict[int, set[str]] = defaultdict(set)
        self.warnings: list[str] = []
        lines = skill.body_lines
        next_filled = _next_non_blank_numbers(lines)
        open_fence: str | None = None
        known_ids = RULES.keys() | SET_RULES.keys()
        for index, (number, text) in enumerate(lines):
            if open_fence is not None:
                if closes_fence(text, open_fence):
                    open_fence = None
                continue
            opening = OPENING_FENCE.match(text)
            if opening:
                open_fence = opening.group(1)
                continue
            # A comment quoted in backticks documents the syntax; it is not a directive.
            for candidate in DIRECTIVE_LIKE.finditer(CODE_SPAN.sub(" ", text)):
                directive = DIRECTIVE.fullmatch(candidate.group())
                if directive is None:
                    self.warnings.append(
                        f"{skill.path}:{number}: ignoring malformed comment {candidate.group()!r}"
                        " (separate rule IDs with spaces only)"
                    )
                    continue
                rule_ids = set(directive["ids"].upper().split()) or {EVERY_RULE}
                for unknown in sorted(rule_ids - known_ids - {EVERY_RULE}):
                    self.warnings.append(
                        f"{skill.path}:{number}: unknown rule ID '{unknown}' in comment"
                    )
                if not directive["next"]:
                    self.whole_file |= rule_ids
                    continue
                target = next_filled[index + 1]
                if target is not None:
                    self.by_line[target] |= rule_ids

    def covers(self, finding: Finding) -> bool:
        silenced = self.whole_file | self.by_line.get(finding.line, set())
        return EVERY_RULE in silenced or finding.rule_id in silenced


def apply_suppressions(
    findings: Iterable[Finding], skills: Iterable[Skill]
) -> tuple[list[Finding], int]:
    """Drop findings silenced by comments in their own SKILL.md; return (kept, suppressed count).

    Comments that look like directives but are malformed or name an unknown rule are
    reported on stderr and silence nothing.
    """
    silenced_by_path = {skill.path: _Silenced(skill) for skill in skills}
    for silenced in silenced_by_path.values():
        for warning in silenced.warnings:
            print(f"skilllint: {warning}", file=sys.stderr)
    kept: list[Finding] = []
    suppressed = 0
    for finding in findings:
        silenced = silenced_by_path.get(finding.path)
        if silenced is not None and silenced.covers(finding):
            suppressed += 1
        else:
            kept.append(finding)
    return kept, suppressed
