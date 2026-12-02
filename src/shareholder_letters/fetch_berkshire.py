#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Download Berkshire Hathaway shareholder letters to a local folder.

Fetches the Chairman's letters (1977 - latest) from berkshirehathaway.com into a
git-ignored folder on your own machine. The 1977-1997 letters are published as
HTML; a plain-text copy of each is written alongside for easy reading and search.

Usage:
  python -m shareholder_letters                       # download to data/berkshire/
  python -m shareholder_letters --out DIR
  python -m shareholder_letters --start-year 2000 --end-year 2024

The letters are copyrighted by their author. This tool only fetches them from
the official site onto your own machine; it never redistributes them, and the
download folder must stay out of version control. See README.md.

Dependencies:
  pip install requests beautifulsoup4
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

import requests
from bs4 import BeautifulSoup

try:  # package import (python -m shareholder_letters ...)
    from . import __version__
except ImportError:  # executed directly as a script
    __version__ = "0"

# === Berkshire site =========================================================
LETTERS_BASE_URL = "https://www.berkshirehathaway.com/letters/"
FIRST_YEAR = 1977
LAST_HTML_YEAR = 1997  # 1977-1997 are published as HTML pages, later years as PDF
# Newest letter confirmed online when this table was last checked. Later years
# are still attempted; a 404 there just means "not published yet".
LAST_VERIFIED_YEAR = 2025
# PDFs that do not follow the usual {year}ltr.pdf name (checked against the
# site's per-year pages, e.g. letters/1999.html).
PDF_NAME_OVERRIDES = {
    1998: "1998pdf.pdf",
    1999: "final1999pdf.pdf",
    2000: "2000pdf.pdf",
    2001: "2001pdf.pdf",
    2002: "2002pdf.pdf",
}
# The site's firewall answers 403 to any User-Agent containing "python-requests"
# (tested), so identify this tool by its own name rather than pose as a browser.
USER_AGENT = f"shareholder-letters/{__version__} (personal research downloader)"
DOWNLOAD_DELAY = 1.0  # seconds between requests to the Berkshire site
# Every HTML letter page carries the company name (checked on all of 1977-1997).
# A proxy or captive-portal page served with HTTP 200 does not, so it is rejected
# instead of being saved as a letter and then skipped forever.
HTML_LETTER_MARKER = b"BERKSHIRE HATHAWAY"
DEFAULT_OUT_DIR = Path("data") / "berkshire"


# === Letter catalogue =======================================================
@dataclass(frozen=True)
class LetterSource:
    """Where one year's letter lives on berkshirehathaway.com."""

    year: int
    url: str
    kind: str  # "html" or "pdf"


@dataclass(frozen=True)
class LocalLetter:
    """A letter on disk: the file as published, plus a text copy for HTML years."""

    year: int
    url: str
    original: Path
    text: Optional[Path] = None  # only for the 1977-1997 HTML letters


def default_end_year(today: Optional[dt.date] = None) -> int:
    """The letter covering year N is published early in year N + 1."""
    return (today or dt.date.today()).year - 1


def letter_sources(start_year: int = FIRST_YEAR, end_year: Optional[int] = None) -> list[LetterSource]:
    end_year = default_end_year() if end_year is None else end_year
    sources = []
    for year in range(max(start_year, FIRST_YEAR), end_year + 1):
        if year <= LAST_HTML_YEAR:
            sources.append(LetterSource(year, f"{LETTERS_BASE_URL}{year}.html", "html"))
        else:
            name = PDF_NAME_OVERRIDES.get(year, f"{year}ltr.pdf")
            sources.append(LetterSource(year, f"{LETTERS_BASE_URL}{name}", "pdf"))
    return sources


# === HTML -> plain text =====================================================
# The 1977-1997 letters are web pages. A plain-text copy is easier to read,
# search and feed to other tools. Sentinels mark structure while whitespace is
# collapsed.
_PARA, _LINE, _CELL = "\x01", "\x02", "\x03"
_BLOCK_TAGS = ("p", "div", "table", "ul", "ol", "blockquote", "center", "h1", "h2", "h3", "h4", "h5", "h6")


def html_to_text(raw: bytes) -> str:
    head = raw[:2048].lower().replace(b'"', b"").replace(b"'", b"")
    encoding = "utf-8" if b"charset=utf-8" in head else "cp1252"
    soup = BeautifulSoup(raw.decode(encoding, errors="replace"), "html.parser")
    for tag in soup(["script", "style", "head", "title"]):
        tag.decompose()

    # <pre> blocks carry hand-aligned tables: keep their whitespace verbatim.
    verbatim: list[str] = []
    for pre in soup.find_all("pre"):
        for br in pre.find_all("br"):
            br.replace_with("\n")  # still a line break inside <pre>
        verbatim.append(pre.get_text())
        pre.replace_with(f"{_PARA}\x00{len(verbatim) - 1}\x00{_PARA}")

    for tag in soup.find_all(["td", "th"]):
        tag.append(_CELL)
    for tag in soup.find_all("br"):
        tag.replace_with(_LINE)
    for tag in soup.find_all(["tr", "li"]):
        tag.append(_LINE)
    for tag in soup.find_all(_BLOCK_TAGS):
        tag.insert_before(_PARA)
        tag.append(_PARA)

    text = re.sub(r"\s+", " ", soup.get_text())
    text = re.sub(r" *([\x01\x02\x03]) *", r"\1", text)
    text = text.replace(_CELL, "\t").replace(_LINE, "\n").replace(_PARA, "\n\n")
    text = re.sub(r"\x00(\d+)\x00", lambda m: verbatim[int(m.group(1))], text)
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return text.strip("\n") + "\n"


def _text_header(source: LetterSource) -> str:
    return (
        f"Berkshire Hathaway Inc. - {source.year} Chairman's Letter to Shareholders\n"
        f"Source: {source.url}\n\n"
    )


# === Download ===============================================================
def _atomic_write(path: Path, data: bytes) -> None:
    """Never leave a truncated file behind that a later run would skip."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    return session


def _to_local(source: LetterSource, out_dir: Path) -> LocalLetter:
    stem = f"{source.year}_berkshire_letter"
    if source.kind == "pdf":
        return LocalLetter(source.year, source.url, out_dir / "original" / f"{stem}.pdf")
    return LocalLetter(
        source.year,
        source.url,
        out_dir / "original" / f"{stem}.html",
        out_dir / "text" / f"{stem}.txt",
    )


def _ensure_text(source: LetterSource, letter: LocalLetter) -> None:
    if letter.text is None:
        return
    stale = not letter.text.exists() or letter.text.stat().st_mtime < letter.original.stat().st_mtime
    if stale:
        text = _text_header(source) + html_to_text(letter.original.read_bytes())
        _atomic_write(letter.text, text.encode("utf-8"))


def download_letters(
    sources: Iterable[LetterSource],
    out_dir: Path,
    *,
    session: Optional[requests.Session] = None,
    offline: bool = False,
    delay: float = DOWNLOAD_DELAY,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[list[LocalLetter], list[int]]:
    """Fetch missing letters. Returns (letters available locally, failed years)."""
    session = session or make_session()
    letters: list[LocalLetter] = []
    failed: list[int] = []
    for source in sources:
        letter = _to_local(source, out_dir)
        if letter.original.exists() and letter.original.stat().st_size > 0:
            print(f"  [SKIP] {source.year} already downloaded")
        elif offline:
            print(f"  [MISS] {source.year} not downloaded yet (run without --skip-download)")
            continue
        else:
            try:
                resp = session.get(source.url, timeout=60)
                if resp.status_code == 404 and source.year > LAST_VERIFIED_YEAR:
                    print(f"  [INFO] {source.year} letter is not published yet")
                    sleep(delay)
                    continue
                resp.raise_for_status()
                data = resp.content
                if not data:
                    raise ValueError("empty response")
                if source.kind == "pdf" and not data.startswith(b"%PDF"):
                    raise ValueError("response is not a PDF")
                if source.kind == "html" and HTML_LETTER_MARKER not in data.upper():
                    raise ValueError("response does not look like a Berkshire letter page")
                _atomic_write(letter.original, data)
                print(f"  [OK] {source.year} ({source.kind.upper()}, {len(data):,} bytes)")
            except Exception as exc:  # keep going; one bad year should not stop the rest
                print(f"  [FAIL] {source.year}: {exc}")
                failed.append(source.year)
                sleep(delay)
                continue
            sleep(delay)
        try:
            _ensure_text(source, letter)
        except Exception as exc:  # same rule as above: one bad year must not stop the rest
            print(f"  [FAIL] {source.year}: could not convert to text: {exc}")
            failed.append(source.year)
            continue
        letters.append(letter)
    return letters, failed


# === CLI ====================================================================
def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download Berkshire Hathaway shareholder letters (1977 - latest) to a local folder.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR,
                        help=f"Download folder (default: {DEFAULT_OUT_DIR}; keep it out of git)")
    parser.add_argument("--start-year", type=int, default=FIRST_YEAR,
                        help=f"First letter year (default: {FIRST_YEAR})")
    parser.add_argument("--end-year", type=int, default=None,
                        help="Last letter year (default: latest published)")
    parser.add_argument("--skip-download", action="store_true",
                        help="Do not contact berkshirehathaway.com; only list and convert files already downloaded")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # Windows consoles default to a legacy code page
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    sources = letter_sources(args.start_year, args.end_year)
    if not sources:
        print("No letters in the requested year range.")
        return 2

    print("=" * 55)
    print(f"  Berkshire Hathaway shareholder letters {sources[0].year}-{sources[-1].year}")
    print("=" * 55)
    letters, failed_years = download_letters(sources, args.out, offline=args.skip_download)
    print(f"\n  [DONE] {len(letters)} letters available in {args.out.resolve()}")
    if failed_years:
        print(f"  [WARN] Failed years: {', '.join(map(str, failed_years))}")
    return 1 if failed_years else 0


if __name__ == "__main__":
    raise SystemExit(main())
