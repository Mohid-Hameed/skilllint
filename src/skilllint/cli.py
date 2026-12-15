import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from skilllint import __version__
from skilllint.discover import discover_skill_files
from skilllint.findings import Severity
from skilllint.output.text import render_text
from skilllint.rules import run_rules
from skilllint.skill import parse_skill

USAGE_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skilllint", description="Lint agent skill folders.")
    parser.add_argument("--version", action="version", version=f"skilllint {__version__}")
    subcommands = parser.add_subparsers(dest="command", required=True)
    check = subcommands.add_parser("check", help="check skill folders")
    check.add_argument("paths", nargs="*", default=["."], help="files or directories to check")
    check.add_argument("--exit-zero", action="store_true", help="always exit 0, even with errors")
    return parser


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

    findings = []
    for skill in skills:
        try:
            findings.extend(run_rules([skill]))
        except OSError as error:
            # Reference rules touch bundled files; a permission problem there has no sensible
            # finding, so name the path and carry on with the other skills.
            culprit = error.filename or skill.path
            print(f"skilllint: cannot check {culprit}: {error.strerror or error}", file=sys.stderr)
            unreadable += 1
    findings.sort(key=lambda finding: finding.sort_key)
    print(render_text(findings, len(skills)))
    if unreadable:
        return USAGE_ERROR
    has_errors = any(finding.severity is Severity.ERROR for finding in findings)
    return 1 if has_errors and not args.exit_zero else 0
