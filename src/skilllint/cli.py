import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from skilllint import __version__
from skilllint.discover import discover_skill_files
from skilllint.findings import Finding, Severity, Summary
from skilllint.output.json_out import render_json
from skilllint.output.sarif import render_sarif
from skilllint.output.text import render_text
from skilllint.rules import describe_rules, run_rules
from skilllint.skill import Skill, parse_skill

USAGE_ERROR = 2
FORMATS = ("text", "json", "sarif")
FAIL_THRESHOLDS = {
    "error": {Severity.ERROR},
    "warning": {Severity.ERROR, Severity.WARNING},
    "info": {Severity.ERROR, Severity.WARNING, Severity.INFO},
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
        choices=[*FAIL_THRESHOLDS, "never"],
        default="error",
        help="lowest severity that makes the exit code 1 (default: error)",
    )
    check.add_argument("--exit-zero", action="store_true", help="alias for --fail-on never")
    return parser


def render(findings: list[Finding], skills: int, output_format: str) -> str:
    if output_format == "json":
        return render_json(findings, Summary.of(findings, skills))
    if output_format == "sarif":
        return render_sarif(findings, describe_rules())
    return render_text(findings, skills)


def fails(findings: list[Finding], fail_on: str) -> bool:
    if fail_on == "never":
        return False
    return any(finding.severity in FAIL_THRESHOLDS[fail_on] for finding in findings)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        skill_files = discover_skill_files(Path(path) for path in args.paths)
    except (OSError, ValueError) as error:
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

    findings = run_rules(skills, report_unreadable)
    print(render(findings, len(skills), args.format))
    if unreadable:
        return USAGE_ERROR
    fail_on = "never" if args.exit_zero else args.fail_on
    return 1 if fails(findings, fail_on) else 0
