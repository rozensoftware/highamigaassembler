"""Entry point: ``python -m rozgefac`` or console script ``rozgefac``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rozgefac",
        description="RozGEfAC — Rozen's Game Environment for Amiga Computers",
    )
    parser.add_argument(
        "project",
        nargs="?",
        type=Path,
        help="Optional .rozproj project file or project directory",
    )
    parser.add_argument(
        "--theme",
        default=None,
        help="Theme pack name (default: rozgefac-dark; also grey-white)",
    )
    args = parser.parse_args(argv)

    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(
            "RozGEfAC requires PySide6. Install with:\n"
            "  .venv/bin/pip install -e '.[ide]'\n"
            "Then run:\n"
            "  .venv/bin/python3 -m rozgefac",
            file=sys.stderr,
        )
        return 1

    from .app import run_app

    return run_app(project=args.project, theme=args.theme)


if __name__ == "__main__":
    sys.exit(main())
