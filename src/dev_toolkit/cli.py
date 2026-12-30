"""Command-line interface utilities."""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from dev_toolkit._version import __version__
from dev_toolkit.jsonl import validate_jsonl

_SIGNATURES = {
    None: "  .------.\n  | >_   |  dev-toolkit\n  '------'  azrvus",
    "validate-jsonl": "  .---.\n  |{ }|  validate-jsonl\n  '--v'  azrvus",
}


def parse_args(args: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for dev-toolkit."""
    parser = argparse.ArgumentParser(
        prog="dev-toolkit",
        description="Developer utility toolkit CLI.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="enable verbose output",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--no-art", action="store_true", help="hide the terminal ASCII signature"
    )
    commands = parser.add_subparsers(dest="command")
    validate = commands.add_parser(
        "validate-jsonl", help="validate a local UTF-8 JSONL evaluation dataset"
    )
    validate.add_argument("path", help="path to the dataset")
    validate.add_argument(
        "--required-key",
        action="append",
        default=[],
        metavar="KEY",
        help="require a top-level key (repeat for multiple keys)",
    )
    tui = commands.add_parser("tui", help="launch the interactive workspace")
    tui.add_argument("--no-motion", action="store_true")
    recap = commands.add_parser("recap", help="summarize repository activity (UTC)")
    recap.add_argument("--year", type=int, default=datetime.now(UTC).year)
    recap.add_argument(
        "--repo", type=Path, default=Path("."), help="local Git directory"
    )
    recap.add_argument("--github", metavar="OWNER/REPO", help="opt into GitHub via gh")
    recap.add_argument(
        "--account", metavar="LOGIN", help="include GitHub account contributions via gh"
    )
    recap.add_argument("--usage", type=Path, help="user-exported usage JSON")
    recap.add_argument("--html", type=Path, help="create a standalone report")
    recap.add_argument("--no-motion", action="store_true")
    parsed = parser.parse_args(args)
    if parsed.command == "recap" and not 1 <= parsed.year <= 9999:
        parser.error("year must be between 1 and 9999")
    return parsed


def main(args: Sequence[str] | None = None) -> int:
    """CLI entrypoint execution."""
    parsed_args = parse_args(args)
    if parsed_args.command == "recap":
        from .recap import run

        return run(parsed_args)
    if parsed_args.command == "tui":
        try:
            from .tui import Workspace
        except ModuleNotFoundError as error:
            if (error.name or "").split(".")[0] not in {"rich", "textual", "pyte"}:
                raise
            print(
                "Install the interactive extra: pip install 'azrvus-dev-toolkit[tui]'",
                file=sys.stderr,
            )
            return 1
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            print("Interactive terminal required.", file=sys.stderr)
            return 1
        Workspace(parsed_args.no_motion or parsed_args.no_art).run()
        return 0
    if sys.stdout.isatty() and not parsed_args.no_art:
        print(_SIGNATURES[parsed_args.command], flush=True)
    if parsed_args.command == "validate-jsonl":
        invalid = False
        for issue in validate_jsonl(parsed_args.path, parsed_args.required_key):
            invalid = True
            location = f"line {issue.line}" if issue.line else "file"
            print(f"{location}: {issue.message}", file=sys.stderr)
        if invalid:
            return 1
        print("Valid JSONL.")
        return 0
    if parsed_args.verbose:
        print("Verbose mode enabled.")
    print("Dev Toolkit CLI operational.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
