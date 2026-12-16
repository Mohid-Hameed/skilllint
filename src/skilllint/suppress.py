from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable

from skilllint.findings import Finding
from skilllint.skill import Skill

DIRECTIVE = re.compile(
    r"<!--\s*skilllint-disable(?P<next>-next-line)?(?P<ids>(?:\s+[A-Za-z]+\d+)*)\s*-->"
)
# A directive without IDs silences every rule; the sentinel cannot clash with a rule ID.
EVERY_RULE = "*"


class _Silenced:
    """The rules a skill's comments silence, for the whole file and for single lines."""

    def __init__(self, skill: Skill) -> None:
        self.whole_file: set[str] = set()
        self.by_line: defaultdict[int, set[str]] = defaultdict(set)
        lines = skill.body_lines
        for index, (_, text) in enumerate(lines):
            for directive in DIRECTIVE.finditer(text):
                rule_ids = set(directive["ids"].upper().split()) or {EVERY_RULE}
                if not directive["next"]:
                    self.whole_file |= rule_ids
                    continue
                # Indexing, not slicing: copying the tail per comment is quadratic.
                for position in range(index + 1, len(lines)):
                    number, later = lines[position]
                    if later.strip():
                        self.by_line[number] |= rule_ids
                        break

    def covers(self, finding: Finding) -> bool:
        silenced = self.whole_file | self.by_line.get(finding.line, set())
        return EVERY_RULE in silenced or finding.rule_id in silenced


def apply_suppressions(
    findings: Iterable[Finding], skills: Iterable[Skill]
) -> tuple[list[Finding], int]:
    """Drop findings silenced by comments in their own SKILL.md; return (kept, suppressed count)."""
    silenced_by_path = {skill.path: _Silenced(skill) for skill in skills}
    kept: list[Finding] = []
    suppressed = 0
    for finding in findings:
        silenced = silenced_by_path.get(finding.path)
        if silenced is not None and silenced.covers(finding):
            suppressed += 1
        else:
            kept.append(finding)
    return kept, suppressed
