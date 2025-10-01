#!/usr/bin/env python3
"""CLI entrypoint for doc-string rewriter."""

import argparse
from pathlib import Path

from docstring_rewriter import rewrite_docstrings


def main():
    """Main CLI entrypoint."""
    parser = argparse.ArgumentParser(
        description="Rewrite doc-strings in Python files, converting RST notation to Markdown."
    )
    parser.add_argument(
        "path",
        type=Path,
        help="Path to Python file or directory to process"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be changed without modifying files"
    )

    args = parser.parse_args()

    if not args.path.exists():
        print(f"Error: Path does not exist: {args.path}")
        return 1

    rewrite_docstrings(args.path, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    exit(main())
