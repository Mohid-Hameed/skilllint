from __future__ import annotations

import errno
import stat
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from skilllint.findings import Finding, Severity
from skilllint.rules import RULES, SET_RULES

CONFIG_NAME = ".skilllint.toml"
KNOWN_KEYS = ("disable", "severity")


class ConfigError(ValueError):
    """The configuration file cannot be read or holds an invalid value."""


@dataclass(frozen=True)
class Config:
    disabled: frozenset[str] = frozenset()
    severities: dict[str, Severity] = field(default_factory=dict)

    def apply(self, findings: Iterable[Finding]) -> list[Finding]:
        """Drop findings of disabled rules and restate severities."""
        kept = []
        for finding in findings:
            if finding.rule_id in self.disabled:
                continue
            override = self.severities.get(finding.rule_id)
            kept.append(replace(finding, severity=override) if override else finding)
        return kept


def find_config(checked_paths: Iterable[Path]) -> Path | None:
    """Look for the config file in the first checked path and then its parents."""
    first = next(iter(checked_paths), None)
    if first is None:
        return None
    start = first.resolve()
    if not start.is_dir():
        start = start.parent
    for directory in (start, *start.parents):
        candidate = directory / CONFIG_NAME
        if candidate.is_file():
            return candidate
    return None


def load_config(path: Path) -> Config:
    """Read and validate a config file; rule IDs are matched case-insensitively, as in comments."""
    return _parse(_read_table(path), path)


def _read_table(path: Path) -> dict[str, object]:
    try:
        # Opening a named pipe blocks until a writer appears.
        if not stat.S_ISREG(path.stat().st_mode):
            raise OSError(errno.EINVAL, "not a regular file", str(path))
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except OSError as error:
        raise ConfigError(f"cannot read config {path}: {error.strerror or error}") from error
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ConfigError(f"invalid config {path}: {error}") from error
    except RecursionError as error:
        # tomllib parses nested arrays recursively and has no depth limit.
        raise ConfigError(f"invalid config {path}: values are nested too deeply") from error


def _parse(table: dict[str, object], path: Path) -> Config:
    unknown_keys = sorted(set(table) - set(KNOWN_KEYS))
    if unknown_keys:
        raise ConfigError(f"{path}: unknown key '{unknown_keys[0]}' (expected disable, severity)")
    disabled = _parse_disable(table.get("disable", []), path)
    severities = _parse_severities(table.get("severity", {}), path)
    known_ids = RULES.keys() | SET_RULES.keys()
    for rule_id in [*disabled, *severities]:
        if rule_id not in known_ids:
            raise ConfigError(f"{path}: unknown rule ID '{rule_id}'")
    return Config(frozenset(disabled), severities)


def _parse_disable(value: object, path: Path) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"{path}: 'disable' must be a list of rule IDs")
    return [rule_id.upper() for rule_id in value]


def _parse_severities(value: object, path: Path) -> dict[str, Severity]:
    if not isinstance(value, dict):
        raise ConfigError(f"{path}: 'severity' must be a table of rule ID = level")
    levels = {level.value: level for level in Severity}
    severities = {}
    for rule_id, level in value.items():
        if not isinstance(level, str) or level not in levels:
            raise ConfigError(
                f"{path}: severity for {rule_id.upper()} must be one of {', '.join(levels)}, "
                f"not {level!r}"
            )
        severities[rule_id.upper()] = levels[level]
    return severities
