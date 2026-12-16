from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from skilllint.findings import Finding, Severity
from skilllint.skill import Skill

# A rule reports (line, message) pairs; run_rules attaches the rule id, severity and path,
# so each rule states its severity once, in its decorator.
Problem = tuple[int, str]
SkillCheck = Callable[[Skill], Iterable[Problem]]


@dataclass(frozen=True)
class Rule:
    id: str
    severity: Severity
    check: SkillCheck


RULES: dict[str, Rule] = {}


def rule(rule_id: str, severity: Severity) -> Callable[[SkillCheck], SkillCheck]:
    def register(check: SkillCheck) -> SkillCheck:
        if rule_id in RULES:
            raise ValueError(f"rule {rule_id} is registered twice")
        RULES[rule_id] = Rule(rule_id, severity, check)
        return check

    return register


def run_rules(
    skills: Iterable[Skill],
    on_unreadable: Callable[[Skill, OSError], None] | None = None,
) -> list[Finding]:
    """Run every rule on every skill.

    A rule that hits an OSError (a bundled file it cannot read) is reported to
    `on_unreadable` and the findings already collected stay; without a callback the
    error propagates.
    """
    findings = []
    for skill in skills:
        for registered in RULES.values():
            try:
                for line, message in registered.check(skill):
                    findings.append(
                        Finding(registered.id, registered.severity, skill.path, line, message)
                    )
            except OSError as error:
                if on_unreadable is None:
                    raise
                on_unreadable(skill, error)
    return sorted(findings, key=lambda finding: finding.sort_key)


# Imported last so the decorator above exists when the rule modules register themselves.
from skilllint.rules import frontmatter, references, trigger  # noqa: E402,F401
