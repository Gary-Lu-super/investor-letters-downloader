"""Command-line entry point.

Usage:
    python -m shareholder_letters                 # download the letters to data/berkshire/
    python -m shareholder_letters --notebook      # ...and also add them to NotebookLM
    python -m shareholder_letters --help
"""
from __future__ import annotations

import os
import sys
from typing import Optional

from . import fetch_berkshire


def main(argv: Optional[list[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["berkshire"]:  # earlier versions used subcommands; keep that spelling working
        argv = argv[1:]
    if os.path.basename(sys.argv[0]) == "__main__.py":  # nicer usage line under `python -m`
        sys.argv[0] = "python -m shareholder_letters"
    return fetch_berkshire.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
