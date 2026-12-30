"""Command-line interface: argument parsing, wiring the stages together, error reporting."""
from __future__ import annotations

import argparse
import csv
import io
import os
import sys
from typing import List, Optional

from . import __version__
from .errors import QueryError
from .evaluator import execute
from .formatters import FORMATTERS
from .inference import infer_schema
from .parser import parse

SUBCOMMANDS = ("query", "schema")

EXIT_OK = 0
EXIT_INPUT_ERROR = 1  # the file is missing or is not readable CSV
EXIT_QUERY_ERROR = 2  # the query is invalid or does not fit the data

_EXAMPLE = 'csvq "select name, age where age > 30 order by age desc limit 5" data/people.csv'


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "-f", "--format", choices=sorted(FORMATTERS), default="table",
        help="output format (default: table)",
    )

    parser = argparse.ArgumentParser(
        prog="csvq",
        description="Query CSV files with a tiny SQL-like language.",
        epilog=f"`query` is the default command, so you can write:\n  {_EXAMPLE}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"csvq {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="{query,schema}")

    query = commands.add_parser("query", parents=[common], help="run a query (default)")
    query.add_argument("query_text", metavar="QUERY", help="e.g. \"select name where age > 30\"")
    query.add_argument("file", metavar="FILE", help="CSV file with a header row")

    schema = commands.add_parser("schema", parents=[common], help="print inferred column types")
    schema.add_argument("file", metavar="FILE", help="CSV file with a header row")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(_with_default_command(args_list))
    try:
        if args.command == "schema":
            return _run_schema(args)
        return _run_query(args)
    except QueryError as err:
        print(f"csvq: {err.render(getattr(args, 'query_text', ''))}", file=sys.stderr)
        return EXIT_QUERY_ERROR
    except BrokenPipeError:
        # The reader (e.g. `head`) went away; silence the flush error at exit.
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
        return EXIT_OK
    except FileNotFoundError:
        print(f"csvq: file not found: {args.file}", file=sys.stderr)
        return EXIT_INPUT_ERROR
    except PermissionError:
        print(f"csvq: permission denied reading {args.file}", file=sys.stderr)
        return EXIT_INPUT_ERROR
    except IsADirectoryError:
        print(f"csvq: {args.file} is a directory, not a CSV file", file=sys.stderr)
        return EXIT_INPUT_ERROR
    except OSError as err:
        print(f"csvq: I/O error on {args.file}: {err.strerror or err}", file=sys.stderr)
        return EXIT_INPUT_ERROR
    except (csv.Error, UnicodeDecodeError) as err:
        print(f"csvq: {args.file} is not valid CSV: {err}", file=sys.stderr)
        return EXIT_INPUT_ERROR


def _with_default_command(argv: List[str]) -> List[str]:
    """Insert `query` when the first argument is not a subcommand."""
    if argv and argv[0] not in SUBCOMMANDS + ("-h", "--help", "--version"):
        return ["query"] + argv
    return argv


def _run_query(args: argparse.Namespace) -> int:
    query = parse(args.query_text)  # lexer + parser
    with _open_csv(args.file) as lines:
        result = execute(query, lines)  # evaluator
        # Format into memory first: an error found while reading rows (for
        # example comparing text with a number) must not leave a half-written
        # result on stdout.
        buffer = io.StringIO()
        FORMATTERS[args.format](result.columns, result.rows, buffer)  # formatter
    sys.stdout.write(buffer.getvalue())
    return EXIT_OK


def _run_schema(args: argparse.Namespace) -> int:
    with _open_csv(args.file) as lines:
        schema = infer_schema(lines)
    rows = [[info.name, info.type, info.empty] for info in schema]
    FORMATTERS[args.format](["column", "type", "empty"], rows, sys.stdout)
    return EXIT_OK


def _open_csv(path: str):
    # newline="" is what the csv module requires; utf-8-sig drops an Excel BOM.
    return open(path, newline="", encoding="utf-8-sig")
