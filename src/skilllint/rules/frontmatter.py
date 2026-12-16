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


@rule(
    "SL001",
    "missing-frontmatter",
    Severity.ERROR,
    "No YAML frontmatter, or the closing --- is missing",
)
def check_has_frontmatter(skill: Skill) -> Iterator[Problem]:
    if not skill.has_frontmatter:
        yield 1, "SKILL.md has no YAML frontmatter"


@rule("SL002", "invalid-yaml", Severity.ERROR, "Frontmatter is not valid YAML, or not a mapping")
def check_yaml_is_valid(skill: Skill) -> Iterator[Problem]:
    if skill.parse_error is not None:
        yield skill.parse_error.line, f"frontmatter is not valid YAML: {skill.parse_error.message}"


@rule("SL003", "missing-name", Severity.ERROR, "Frontmatter has no name")
def check_has_name(skill: Skill) -> Iterator[Problem]:
    if _has_usable_frontmatter(skill) and _is_missing(skill, "name"):
        yield 1, "frontmatter is missing required field 'name'"


@rule("SL004", "missing-description", Severity.ERROR, "Frontmatter has no description")
def check_has_description(skill: Skill) -> Iterator[Problem]:
    if _has_usable_frontmatter(skill) and _is_missing(skill, "description"):
        yield 1, "frontmatter is missing required field 'description'"


@rule(
    "SL005",
    "invalid-name",
    Severity.ERROR,
    "name is not lowercase letters, digits and single hyphens, or is over 64 characters",
)
def check_name_format(skill: Skill) -> Iterator[Problem]:
    if not _has_usable_frontmatter(skill) or _is_missing(skill, "name"):
        return
    name = str(skill.frontmatter["name"])
    if len(name) > MAX_NAME_LENGTH or not NAME_PATTERN.fullmatch(name):
        yield (
            skill.key_lines.get("name", 1),
            f"name '{name}' must be lowercase letters, digits and hyphens, "
            f"at most {MAX_NAME_LENGTH} characters",
        )


@rule("SL006", "name-folder-mismatch", Severity.WARNING, "name differs from the folder name")
def check_name_matches_folder(skill: Skill) -> Iterator[Problem]:
    if not _has_usable_frontmatter(skill) or _is_missing(skill, "name"):
        return
    name = str(skill.frontmatter["name"])
    if name != skill.folder.name:
        yield (
            skill.key_lines.get("name", 1),
            f"name '{name}' does not match folder name '{skill.folder.name}'",
        )


@rule("SL007", "description-too-long", Severity.ERROR, "description is over 1024 characters")
def check_description_length(skill: Skill) -> Iterator[Problem]:
    description = skill.frontmatter.get("description") if _has_usable_frontmatter(skill) else None
    if isinstance(description, str) and len(description) > MAX_DESCRIPTION_LENGTH:
        yield skill.key_lines.get("description", 1), "description is longer than 1024 characters"


@rule("SL008", "unknown-key", Severity.INFO, "Frontmatter has an unknown key")
def check_known_keys(skill: Skill) -> Iterator[Problem]:
    if not _has_usable_frontmatter(skill):
        return
    for key in skill.frontmatter:
        if key not in ALLOWED_KEYS:
            yield skill.key_lines.get(str(key), 1), f"unknown frontmatter key '{key}'"
