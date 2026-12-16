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
    try:
        # Opening a named pipe blocks until a writer appears.
        if not stat.S_ISREG(path.stat().st_mode):
            raise OSError(errno.EINVAL, "not a regular file", str(path))
        with path.open("rb") as handle:
            table = tomllib.load(handle)
    except OSError as error:
        raise ConfigError(f"cannot read config {path}: {error.strerror or error}") from error
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ConfigError(f"invalid config {path}: {error}") from error
    except RecursionError as error:
        # tomllib parses nested arrays recursively and has no depth limit.
        raise ConfigError(f"invalid config {path}: values are nested too deeply") from error

    unknown_keys = sorted(set(table) - set(KNOWN_KEYS))
    if unknown_keys:
        raise ConfigError(f"{path}: unknown key '{unknown_keys[0]}' (expected disable, severity)")

    known_ids = RULES.keys() | SET_RULES.keys()

    disable = table.get("disable", [])
    if not isinstance(disable, list) or not all(isinstance(item, str) for item in disable):
        raise ConfigError(f"{path}: 'disable' must be a list of rule IDs")

    severity_table = table.get("severity", {})
    if not isinstance(severity_table, dict):
        raise ConfigError(f"{path}: 'severity' must be a table of rule ID = level")

    # Comments accept any case, so the config does too.
    disable = [rule_id.upper() for rule_id in disable]
    severity_table = {rule_id.upper(): level for rule_id, level in severity_table.items()}

    for rule_id in [*disable, *severity_table]:
        if rule_id not in known_ids:
            raise ConfigError(f"{path}: unknown rule ID '{rule_id}'")

    levels = {level.value: level for level in Severity}
    severities = {}
    for rule_id, level in severity_table.items():
        if not isinstance(level, str) or level not in levels:
            raise ConfigError(
                f"{path}: severity for {rule_id} must be one of {', '.join(levels)}, not {level!r}"
            )
        severities[rule_id] = levels[level]

    return Config(frozenset(disable), severities)
