from __future__ import annotations

import re
from collections.abc import Iterator

from skilllint.findings import Severity
from skilllint.rules import Problem, rule
from skilllint.skill import Skill

ALLOWED_KEYS = ("name", "description", "license", "allowed-tools", "metadata", "compatibility")
NAME_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024


def _has_usable_frontmatter(skill: Skill) -> bool:
    return skill.has_frontmatter and skill.parse_error is None


def _is_missing(skill: Skill, key: str) -> bool:
    """True when a key is absent, null (`name:`), or a string that is blank."""
    value = skill.frontmatter.get(key)
    return value is None or (isinstance(value, str) and not value.strip())


def _is_collection_name(skill: Skill) -> bool:
    name = skill.frontmatter.get("name")
    return _has_usable_frontmatter(skill) and isinstance(name, list | dict)


def _name_text(skill: Skill) -> str | None:
    """The name as text, or None when it is absent, blank or a list or mapping."""
    if not _has_usable_frontmatter(skill) or _is_missing(skill, "name"):
        return None
    if _is_collection_name(skill):
        return None
    return str(skill.frontmatter["name"])


@rule(
    "SL001",
    "missing-frontmatter",
    Severity.ERROR,
    "No YAML frontmatter, or the closing --- is missing",
    "The loader reads name and description from the frontmatter; without it the skill never loads.",
    "Start SKILL.md with a --- line, add the YAML keys, and close them with another --- line.",
)
def check_has_frontmatter(skill: Skill) -> Iterator[Problem]:
    if not skill.has_frontmatter:
        yield 1, "SKILL.md has no YAML frontmatter"


@rule(
    "SL002",
    "invalid-yaml",
    Severity.ERROR,
    "Frontmatter is not valid YAML, or not a mapping",
    "A YAML syntax error, or frontmatter that is not a mapping of keys to values, makes "
    "the loader drop the skill.",
    "Fix the YAML at the reported line. Quote values that contain a colon.",
)
def check_yaml_is_valid(skill: Skill) -> Iterator[Problem]:
    if skill.parse_error is not None:
        yield skill.parse_error.line, f"frontmatter is not valid YAML: {skill.parse_error.message}"


@rule(
    "SL003",
    "missing-name",
    Severity.ERROR,
    "Frontmatter has no name",
    "The name identifies the skill to the agent; a skill without one is not loaded.",
    "Add a name key, for example name: pdf-tools.",
)
def check_has_name(skill: Skill) -> Iterator[Problem]:
    if _has_usable_frontmatter(skill) and _is_missing(skill, "name"):
        yield 1, "frontmatter is missing required field 'name'"


@rule(
    "SL004",
    "missing-description",
    Severity.ERROR,
    "Frontmatter has no description",
    "The agent decides whether to use a skill from its description alone; without one the "
    "skill is never chosen.",
    "Add a description key that says what the skill does and when to use it.",
)
def check_has_description(skill: Skill) -> Iterator[Problem]:
    if _has_usable_frontmatter(skill) and _is_missing(skill, "description"):
        yield 1, "frontmatter is missing required field 'description'"


@rule(
    "SL005",
    "invalid-name",
    Severity.ERROR,
    "name is not lowercase letters, digits and single hyphens, or is over 64 characters",
    "Loaders accept only lowercase letters, digits and single hyphens, up to 64 "
    "characters, and reject other names.",
    "Rename it to lowercase words joined by single hyphens, such as pdf-tools, with no "
    "leading or trailing hyphen.",
)
def check_name_format(skill: Skill) -> Iterator[Problem]:
    if _is_collection_name(skill):
        # Echoing a collection would copy it into the report; aliases can expand to megabytes.
        yield skill.key_lines.get("name", 1), "name must be a string, not a list or mapping"
        return
    name = _name_text(skill)
    if name is None:
        return
    if len(name) > MAX_NAME_LENGTH or not NAME_PATTERN.fullmatch(name):
        yield (
            skill.key_lines.get("name", 1),
            f"name '{name}' must be lowercase letters, digits and hyphens, "
            f"at most {MAX_NAME_LENGTH} characters",
        )


@rule(
    "SL006",
    "name-folder-mismatch",
    Severity.WARNING,
    "name differs from the folder name",
    "People and tools locate a skill by its folder, so a different name makes it hard to "
    "find and can clash with the loader's expectations.",
    "Rename the folder or change name so the two are identical.",
)
def check_name_matches_folder(skill: Skill) -> Iterator[Problem]:
    name = _name_text(skill)
    if name is not None and name != skill.folder.name:
        yield (
            skill.key_lines.get("name", 1),
            f"name '{name}' does not match folder name '{skill.folder.name}'",
        )


@rule(
    "SL007",
    "description-too-long",
    Severity.ERROR,
    "description is over 1024 characters",
    "Loaders reject or cut descriptions over 1024 characters, which can hide the part "
    "that tells the agent when to trigger.",
    "Shorten the description to 1024 characters or fewer and move detail into the body "
    "of SKILL.md.",
)
def check_description_length(skill: Skill) -> Iterator[Problem]:
    description = skill.frontmatter.get("description") if _has_usable_frontmatter(skill) else None
    if isinstance(description, str) and len(description) > MAX_DESCRIPTION_LENGTH:
        yield skill.key_lines.get("description", 1), "description is longer than 1024 characters"


@rule(
    "SL008",
    "unknown-key",
    Severity.INFO,
    "Frontmatter has an unknown key",
    "A key outside the supported set is ignored by the loader, so it is usually a typo or "
    "a setting that has no effect.",
    "Remove the key, fix its spelling, or move custom values under metadata.",
)
def check_known_keys(skill: Skill) -> Iterator[Problem]:
    if not _has_usable_frontmatter(skill):
        return
    for key in skill.frontmatter:
        if key not in ALLOWED_KEYS:
            yield skill.key_lines.get(str(key), 1), f"unknown frontmatter key '{key}'"
