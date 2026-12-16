from __future__ import annotations

import re
from collections.abc import Iterator

from skilllint.findings import Severity
from skilllint.rules import Problem, rule
from skilllint.skill import Skill

MIN_DESCRIPTION_WORDS = 8
VAGUE_PHRASES = (
    "helps with",
    "a skill for",
    "various",
    "stuff",
    "things",
    "etc",
    "and more",
    "misc",
)
TRIGGER_CLAUSES = ("use when", "use this when", "use for", "when the user", "when asked")

# Whole-word match, so "etc" does not fire inside "etcd" and "things" not inside "anything".
VAGUE_PATTERN = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(phrase) for phrase in VAGUE_PHRASES) + r")(?!\w)",
    re.IGNORECASE,
)


def _description(skill: Skill) -> str | None:
    """The description text, or None when SL002/SL004 already cover a missing or odd one."""
    if skill.parse_error is not None:
        return None
    description = skill.frontmatter.get("description")
    if isinstance(description, str) and description.strip():
        return description
    return None


@rule("SL201", Severity.WARNING)
def check_description_length_in_words(skill: Skill) -> Iterator[Problem]:
    description = _description(skill)
    if description is None:
        return
    words = len(description.split())
    if words < MIN_DESCRIPTION_WORDS:
        yield (
            skill.key_line("description"),
            f"description is too short to trigger reliably "
            f"({words} words, want at least {MIN_DESCRIPTION_WORDS})",
        )


@rule("SL202", Severity.WARNING)
def check_description_wording(skill: Skill) -> Iterator[Problem]:
    description = _description(skill)
    if description is None:
        return
    vague = VAGUE_PATTERN.search(description)
    if vague:
        yield (
            skill.key_line("description"),
            f"description uses vague wording: '{vague.group(1).lower()}'",
        )


@rule("SL203", Severity.INFO)
def check_description_has_trigger_clause(skill: Skill) -> Iterator[Problem]:
    description = _description(skill)
    if description is None:
        return
    lowered = " ".join(description.lower().split())
    if not any(clause in lowered for clause in TRIGGER_CLAUSES):
        yield (
            skill.key_line("description"),
            "description has no trigger clause such as 'Use when ...'",
        )
