"""Unified CLI dispatcher.

Usage:
    python -m shareholder_letters berkshire [--out DIR] [--notebook] [--skip-download]
    python -m shareholder_letters jpm-dimon [--out DIR] [--start-year YEAR]
    python -m shareholder_letters investors  [--only NAMES] [--gdrive] [--notebook] [--skip-download]
    python -m shareholder_letters dimon-youtube [--out DIR] [--no-search]

Each subcommand forwards remaining argv to the underlying script's main().
"""
from __future__ import annotations

import sys


USAGE = """\
Shareholder Letters Archive — unified CLI

Subcommands:
  berkshire       Download Berkshire Hathaway letters (1977-) and add them to a
                  Gemini Notebook (NotebookLM) notebook through the official API
  jpm-dimon       Download Jamie Dimon's JPMorgan Chase shareholder letters (2005-)
  investors       Download letters from 6 legendary investors (Buffett, Marks, ...)
  dimon-youtube   Collect 2026 YouTube videos featuring Jamie Dimon (metadata + captions)

Examples:
  python -m shareholder_letters berkshire --notebook
  python -m shareholder_letters jpm-dimon --out data/jpm_dimon
  python -m shareholder_letters investors --only buffett --gdrive
  python -m shareholder_letters dimon-youtube --out data/dimon_youtube

Run any subcommand with --help for detailed flags.
"""


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in {"-h", "--help"}:
        print(USAGE)
        return 0

    cmd, rest = argv[0], argv[1:]
    sys.argv = [f"shareholder_letters {cmd}", *rest]

    if cmd == "berkshire":
        from . import fetch_berkshire
        return fetch_berkshire.main() or 0
    if cmd == "jpm-dimon":
        from . import fetch_jpm_dimon
        return fetch_jpm_dimon.main() or 0
    if cmd == "investors":
        from . import fetch_investor_letters
        return fetch_investor_letters.main() or 0
    if cmd == "dimon-youtube":
        from . import fetch_dimon_youtube
        return fetch_dimon_youtube.main() or 0

    print(f"Unknown subcommand: {cmd}\n", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
