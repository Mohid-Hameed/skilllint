import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from skilllint import __version__
from skilllint.config import CONFIG_NAME, Config, ConfigError, find_config, load_config
from skilllint.discover import discover_skill_files
from skilllint.findings import Finding, Severity, Summary
from skilllint.output.json_out import render_json
from skilllint.output.sarif import render_sarif
from skilllint.output.text import render_text
from skilllint.rules import Rule, SetRule, all_rules, describe_rules, find_rule, run_rules
from skilllint.skill import Skill, parse_skill
from skilllint.suppress import apply_suppressions

USAGE_ERROR = 2
FORMATS = ("text", "json", "sarif")
FAIL_ON_LEVELS = {
    "error": Severity.ERROR,
    "warning": Severity.WARNING,
    "info": Severity.INFO,
    "never": None,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skilllint", description="Lint agent skill folders.")
    parser.add_argument("--version", action="version", version=f"skilllint {__version__}")
    subcommands = parser.add_subparsers(dest="command", required=True)
    check = subcommands.add_parser("check", help="check skill folders")
    check.add_argument("paths", nargs="*", default=["."], help="files or directories to check")
    check.add_argument("--format", choices=FORMATS, default="text", help="output format")
    check.add_argument(
        "--fail-on",
        choices=list(FAIL_ON_LEVELS),
        default="error",
        help="lowest severity that makes the exit code 1 (default: error)",
    )
    check.add_argument("--exit-zero", action="store_true", help="alias for --fail-on never")
    check.add_argument(
        "--config",
        type=Path,
        help=f"config file (default: nearest {CONFIG_NAME} above the first path)",
    )
    subcommands.add_parser("rules", help="list every rule")
    explain = subcommands.add_parser("explain", help="explain one rule")
    explain.add_argument("rule_id", metavar="RULE_ID", help="rule to explain, such as SL204")
    return parser


def list_rules() -> str:
    return "\n".join(
        f"{rule.id} {rule.slug} {rule.severity.value} {rule.summary}" for rule in all_rules()
    )


def explain_rule(rule: Rule | SetRule) -> str:
    return (
        f"{rule.id} {rule.slug} ({rule.severity.value})\n\n"
        f"{rule.summary}\n\n"
        f"Why it matters: {rule.rationale}\n\n"
        f"How to fix: {rule.fix}"
    )


def render(findings: list[Finding], summary: Summary, output_format: str) -> str:
    if output_format == "json":
        return render_json(findings, summary)
    if output_format == "sarif":
        return render_sarif(findings, describe_rules())
    return render_text(findings, summary)


def fails(findings: list[Finding], threshold: Severity | None) -> bool:
    if threshold is None:
        return False
    return any(finding.severity.rank <= threshold.rank for finding in findings)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "rules":
        print(list_rules())
        return 0
    if args.command == "explain":
        # str.upper() folds characters such as "ſ" into ASCII letters, so only fold ASCII input.
        found = find_rule(args.rule_id.upper()) if args.rule_id.isascii() else None
        if found is None:
            print(f"skilllint: unknown rule {args.rule_id}", file=sys.stderr)
            return USAGE_ERROR
        print(explain_rule(found))
        return 0
    if any(path == "" for path in args.paths):
        print("skilllint: path must not be empty", file=sys.stderr)
        return USAGE_ERROR
    try:
        skill_files = discover_skill_files(Path(path) for path in args.paths)
    except (OSError, ValueError) as error:
        print(f"skilllint: {error}", file=sys.stderr)
        return USAGE_ERROR

    try:
        config_path = args.config or find_config(Path(path) for path in args.paths)
        config = load_config(config_path) if config_path else Config()
    except (OSError, ConfigError) as error:
        print(f"skilllint: {error}", file=sys.stderr)
        return USAGE_ERROR

    skills = []
    unreadable = 0
    for path in skill_files:
        try:
            skills.append(parse_skill(path))
        except OSError as error:
            print(f"skilllint: cannot read {path}: {error.strerror or error}", file=sys.stderr)
            unreadable += 1
        except UnicodeDecodeError as error:
            print(f"skilllint: {path} is not valid UTF-8 ({error.reason})", file=sys.stderr)
            unreadable += 1

    def report_unreadable(skill: Skill, error: OSError) -> None:
        nonlocal unreadable
        # Reference rules touch bundled files; a permission problem there has no sensible
        # finding, so name the path and keep the findings from the other rules and skills.
        culprit = error.filename or skill.path
        print(f"skilllint: cannot check {culprit}: {error.strerror or error}", file=sys.stderr)
        unreadable += 1

    findings, suppressed = apply_suppressions(
        config.apply(run_rules(skills, report_unreadable)), skills
    )
    summary = Summary.of(findings, len(skills), suppressed)
    print(render(findings, summary, args.format))
    if unreadable:
        return USAGE_ERROR
    threshold = None if args.exit_zero else FAIL_ON_LEVELS[args.fail_on]
    return 1 if fails(findings, threshold) else 0


def run() -> NoReturn:
    """Console entry point: run `main` and end quietly if the reader of stdout goes away."""
    try:
        exit_code = main()
        sys.stdout.flush()
    except BrokenPipeError:
        # Point stdout at devnull so the interpreter's exit-time flush does not print a
        # second error (for example after `skilllint rules | head`).
        devnull = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(devnull, sys.stdout.fileno())
        finally:
            os.close(devnull)
        exit_code = 1
    sys.exit(exit_code)
