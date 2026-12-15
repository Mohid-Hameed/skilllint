from __future__ import annotations

import re
from collections.abc import Iterator

from skilllint.findings import Severity
from skilllint.rules import Problem, rule
from skilllint.skill import Skill, split_lines

ALLOWED_KEYS = ("name", "description", "license", "allowed-tools", "metadata", "compatibility")
NAME_PATTERN = re.compile(r"[a-z0-9-]+")
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024


def _key_line(skill: Skill, key: str) -> int:
    """File line of a top-level frontmatter key, or line 1 when it is absent."""
    last_line = skill.frontmatter_end_line or 1
    lines = split_lines(skill.text)
    # YAML allows quoted keys, so `"name": x` is the same key as `name: x`.
    key_pattern = re.compile(rf"""(["']?){re.escape(key)}\1\s*:""")
    for number in range(2, last_line):
        if key_pattern.match(lines[number - 1]):
            return number
    return 1


def _has_usable_frontmatter(skill: Skill) -> bool:
    return skill.has_frontmatter and skill.parse_error is None


def _is_missing(skill: Skill, key: str) -> bool:
    """True when a key is absent or has an empty value such as `name:`."""
    return skill.frontmatter.get(key) is None


@rule("SL001", "no-frontmatter", Severity.ERROR, "SKILL.md has no YAML frontmatter")
def check_has_frontmatter(skill: Skill) -> Iterator[Problem]:
    if not skill.has_frontmatter:
        yield 1, "SKILL.md has no YAML frontmatter"


@rule("SL002", "invalid-yaml", Severity.ERROR, "frontmatter is not valid YAML")
def check_yaml_is_valid(skill: Skill) -> Iterator[Problem]:
    if skill.parse_error is not None:
        yield skill.parse_error.line, f"frontmatter is not valid YAML: {skill.parse_error.message}"


@rule("SL003", "missing-name", Severity.ERROR, "frontmatter is missing required field 'name'")
def check_has_name(skill: Skill) -> Iterator[Problem]:
    if _has_usable_frontmatter(skill) and _is_missing(skill, "name"):
        yield 1, "frontmatter is missing required field 'name'"


@rule(
    "SL004",
    "missing-description",
    Severity.ERROR,
    "frontmatter is missing required field 'description'",
)
def check_has_description(skill: Skill) -> Iterator[Problem]:
    if _has_usable_frontmatter(skill) and _is_missing(skill, "description"):
        yield 1, "frontmatter is missing required field 'description'"


@rule(
    "SL005",
    "invalid-name",
    Severity.ERROR,
    "name must be lowercase letters, digits and hyphens, at most 64 characters",
)
def check_name_format(skill: Skill) -> Iterator[Problem]:
    if not _has_usable_frontmatter(skill) or _is_missing(skill, "name"):
        return
    name = str(skill.frontmatter["name"])
    if len(name) > MAX_NAME_LENGTH or not NAME_PATTERN.fullmatch(name):
        yield (
            _key_line(skill, "name"),
            f"name '{name}' must be lowercase letters, digits and hyphens, at most 64 characters",
        )


@rule("SL006", "name-folder-mismatch", Severity.WARNING, "name does not match the folder name")
def check_name_matches_folder(skill: Skill) -> Iterator[Problem]:
    if not _has_usable_frontmatter(skill) or _is_missing(skill, "name"):
        return
    name = str(skill.frontmatter["name"])
    if name != skill.folder.name:
        yield (
            _key_line(skill, "name"),
            f"name '{name}' does not match folder name '{skill.folder.name}'",
        )


@rule("SL007", "description-too-long", Severity.ERROR, "description is longer than 1024 characters")
def check_description_length(skill: Skill) -> Iterator[Problem]:
    description = skill.frontmatter.get("description") if _has_usable_frontmatter(skill) else None
    if isinstance(description, str) and len(description) > MAX_DESCRIPTION_LENGTH:
        yield _key_line(skill, "description"), "description is longer than 1024 characters"


@rule("SL008", "unknown-key", Severity.INFO, "unknown frontmatter key")
def check_known_keys(skill: Skill) -> Iterator[Problem]:
    if not _has_usable_frontmatter(skill):
        return
    for key in skill.frontmatter:
        if key not in ALLOWED_KEYS:
            yield _key_line(skill, str(key)), f"unknown frontmatter key '{key}'"
