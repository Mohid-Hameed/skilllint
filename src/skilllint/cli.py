import argparse
from collections.abc import Sequence

from skilllint import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skilllint", description="Lint agent skill folders.")
    parser.add_argument("--version", action="version", version=f"skilllint {__version__}")
    subcommands = parser.add_subparsers(dest="command", required=True)
    check = subcommands.add_parser("check", help="check skill folders")
    check.add_argument("paths", nargs="*", default=["."], help="files or directories to check")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "check":
        print("Checked 0 skills: 0 errors, 0 warnings")
    return 0
