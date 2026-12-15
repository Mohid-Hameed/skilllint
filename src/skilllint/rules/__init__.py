from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from skilllint.findings import Finding, Severity
from skilllint.skill import Skill

# A rule reports (line, message) pairs; run_rules attaches the rule id, severity and path.
# That keeps severity in one place, so config overrides can change it later.
Problem = tuple[int, str]
SkillCheck = Callable[[Skill], Iterable[Problem]]


@dataclass(frozen=True)
class Rule:
    id: str
    slug: str
    severity: Severity
    summary: str
    check: SkillCheck


RULES: dict[str, Rule] = {}


def rule(
    rule_id: str, slug: str, severity: Severity, summary: str
) -> Callable[[SkillCheck], SkillCheck]:
    def register(check: SkillCheck) -> SkillCheck:
        if rule_id in RULES:
            raise ValueError(f"rule {rule_id} is registered twice")
        RULES[rule_id] = Rule(rule_id, slug, severity, summary, check)
        return check

    return register


def run_rules(skills: Iterable[Skill]) -> list[Finding]:
    findings = [
        Finding(registered.id, registered.severity, skill.path, line, message)
        for skill in skills
        for registered in RULES.values()
        for line, message in registered.check(skill)
    ]
    return sorted(findings, key=lambda finding: finding.sort_key)


# Imported last so the decorator above exists when the rule modules register themselves.
from skilllint.rules import frontmatter  # noqa: E402,F401
