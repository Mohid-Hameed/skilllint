from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from skilllint.findings import Finding, Severity
from skilllint.skill import Skill

# A rule reports (line, message) pairs; run_rules attaches the rule id, severity and path,
# so each rule states its severity once, in its decorator.
Problem = tuple[int, str]
SkillCheck = Callable[[Skill], Iterable[Problem]]
# A set rule sees every skill of the run, so it names the skill each problem belongs to.
SetProblem = tuple[Skill, int, str]
SetCheck = Callable[[list[Skill]], Iterable[SetProblem]]


@dataclass(frozen=True)
class Rule:
    id: str
    severity: Severity
    check: SkillCheck


@dataclass(frozen=True)
class SetRule:
    id: str
    severity: Severity
    check: SetCheck


RULES: dict[str, Rule] = {}
SET_RULES: dict[str, SetRule] = {}


def rule(rule_id: str, severity: Severity) -> Callable[[SkillCheck], SkillCheck]:
    def register(check: SkillCheck) -> SkillCheck:
        if rule_id in RULES or rule_id in SET_RULES:
            raise ValueError(f"rule {rule_id} is registered twice")
        RULES[rule_id] = Rule(rule_id, severity, check)
        return check

    return register


def set_rule(rule_id: str, severity: Severity) -> Callable[[SetCheck], SetCheck]:
    def register(check: SetCheck) -> SetCheck:
        if rule_id in RULES or rule_id in SET_RULES:
            raise ValueError(f"rule {rule_id} is registered twice")
        SET_RULES[rule_id] = SetRule(rule_id, severity, check)
        return check

    return register


def run_rules(
    skills: Iterable[Skill],
    on_unreadable: Callable[[Skill, OSError], None] | None = None,
) -> list[Finding]:
    """Run every per-skill rule on every skill, then every set rule on all skills together.

    A rule that hits an OSError (a bundled file it cannot read) is reported to
    `on_unreadable` and the findings already collected stay; without a callback the
    error propagates.
    """
    skills = list(skills)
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
    for registered_set in SET_RULES.values():
        for skill, line, message in registered_set.check(skills):
            findings.append(
                Finding(registered_set.id, registered_set.severity, skill.path, line, message)
            )
    return sorted(findings, key=lambda finding: finding.sort_key)


# Imported last so the decorator above exists when the rule modules register themselves.
from skilllint.rules import frontmatter, references, trigger  # noqa: E402,F401
