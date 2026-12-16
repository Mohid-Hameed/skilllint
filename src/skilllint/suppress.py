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
                target = next((n for n, later in lines[index + 1 :] if later.strip()), None)
                if target is not None:
                    self.by_line[target] |= rule_ids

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
