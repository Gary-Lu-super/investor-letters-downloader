#!/usr/bin/env python3
"""
Download Jamie Dimon's JPMorgan Chase shareholder letters and organize them
into one categorized output folder.

Official source index:
https://www.jpmorganchase.com/ir/annual-report

Usage:
    python fetch_jpm_dimon_letters.py
    python fetch_jpm_dimon_letters.py --out jpm_dimon_letters --start-year 2005

Uses PyMuPDF for cleaner PDF extraction when available, otherwise falls back to pypdf:
    python -m pip install pymupdf pypdf

Minimum dependency:
    python -m pip install pypdf
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


ANNUAL_REPORT_URL = "https://www.jpmorganchase.com/ir/annual-report"
USER_AGENT = (
    "Mozilla/5.0 (compatible; DimonLetterArchiver/1.0; "
    "+https://www.jpmorganchase.com/ir/annual-report)"
)


@dataclass(frozen=True)
class Token:
    kind: str
    text: str = ""
    href: str = ""


@dataclass(frozen=True)
class LetterSource:
    year: int
    label: str
    pdf_url: str
    discovered_from: str


@dataclass
class ManifestRow:
    year: int
    pdf_url: str
    pdf_file: str
    txt_file: str
    md_file: str
    bytes: int
    sha256: str
    text_chars: int


class LinkTextParser(HTMLParser):
    """Small HTML tokenizer that keeps nearby text and links in page order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.tokens: list[Token] = []
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "noscript"}:
            self._skip_depth += 1
            return

        attr_map = {key.lower(): value for key, value in attrs}
        if tag == "a":
            self._anchor_href = attr_map.get("href")
            self._anchor_text = []
            return

        if tag == "img":
            alt = attr_map.get("alt")
            if alt:
                self._add_text(alt)

        if tag == "input":
            value = attr_map.get("value") or ""
            if value:
                self._add_text(value)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1
            return

        if tag == "a" and self._anchor_href:
            text = clean_inline_text(" ".join(self._anchor_text))
            self.tokens.append(Token(kind="link", text=text, href=self._anchor_href))
            self._anchor_href = None
            self._anchor_text = []

    def handle_data(self, data: str) -> None:
        self._add_text(data)

    def handle_entityref(self, name: str) -> None:
        self._add_text(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self._add_text(f"&#{name};")

    def _add_text(self, text: str) -> None:
        if self._skip_depth:
            return
        text = unescape(text)
        if self._anchor_href is not None:
            self._anchor_text.append(text)
        elif clean_inline_text(text):
            self.tokens.append(Token(kind="text", text=text))


def clean_inline_text(text: str) -> str:
    return re.sub(r"\s+", " ", unescape(text)).strip()


def request_bytes(url: str, timeout: int = 60, tries: int = 3) -> bytes:
    last_error: Exception | None = None
    for attempt in range(1, tries + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=timeout) as response:
                status = getattr(response, "status", response.getcode())
                if status and int(status) >= 400:
                    raise HTTPError(url, status, f"HTTP {status}", response.headers, response)
                return response.read()
        except (HTTPError, URLError, TimeoutError) as exc:
            last_error = exc
            if attempt < tries:
                time.sleep(1.5 * attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}") from last_error


def discover_letter_sources(index_url: str, debug_links: bool = False) -> list[LetterSource]:
    html = request_bytes(index_url).decode("utf-8", errors="replace")
    parser = LinkTextParser()
    parser.feed(html)

    sources: dict[int, LetterSource] = {}
    pdf_link_count = 0
    rolling_text = ""
    recent_text = ""
    current_year: int | None = None

    for token in parser.tokens:
        if token.kind == "text":
            text = clean_inline_text(token.text)
            if not text:
                continue

            rolling_text = f"{rolling_text} {text}"[-1200:]
            recent_text = f"{recent_text} {text}"[-500:]
            maybe_year = infer_current_year(rolling_text)
            if maybe_year:
                current_year = maybe_year
            continue

        href = urljoin(index_url, token.href)
        path = urlparse(href).path.lower()
        if ".pdf" not in path:
            recent_text = ""
            continue

        pdf_link_count += 1
        link_text = clean_inline_text(token.text)
        label_context = clean_inline_text(f"{recent_text} {link_text}")
        year = infer_year(label_context, href, current_year)
        if debug_links:
            print(
                "DEBUG pdf-link "
                f"year={year} label={label_context[:180]!r} href={href}"
            )
        if year and is_chairman_or_dimon_letter(label_context):
            sources[year] = LetterSource(
                year=year,
                label=label_context,
                pdf_url=href,
                discovered_from=index_url,
            )

        recent_text = ""

    if debug_links:
        print(f"DEBUG tokens={len(parser.tokens)} pdf_links={pdf_link_count}")

    return [sources[year] for year in sorted(sources)]


def infer_current_year(text: str) -> int | None:
    matches = list(
        re.finditer(r"\b(20[0-2][0-9]|200[5-9])\s+Annual\s+Report\b", text, re.I)
    )
    if not matches:
        return None
    return int(matches[-1].group(1))


def infer_year(label: str, url: str, current_year: int | None) -> int | None:
    if current_year and 2005 <= current_year <= 2099:
        return current_year

    candidates = re.findall(r"\b(20[0-2][0-9]|200[5-9])\b", f"{label} {url}")
    if not candidates:
        return None
    return int(candidates[-1])


def is_chairman_or_dimon_letter(label: str) -> bool:
    norm = clean_inline_text(label).lower()

    if any(
        phrase in norm
        for phrase in (
            "line of business",
            "letters to shareholders from line of business",
            "complete annual report",
            "proxy",
            "financial highlights",
            "management's discussion",
            "consolidated financial",
            "corporate data",
        )
    ):
        return False

    if "chairman and ceo letter to shareholders" in norm:
        return True

    # Older annual report sections label the Dimon PDF simply as "Letter to shareholders".
    # Exclude proxy-related one-off shareholder letters such as "2013 Letter to Shareholders".
    if re.search(r"\b20[0-2][0-9]\s+letter to shareholders\b", norm):
        return False
    if "letter to shareholders" in norm:
        return True

    return False


def filter_years(
    sources: Iterable[LetterSource], start_year: int, end_year: int | None
) -> list[LetterSource]:
    result = []
    for source in sources:
        if source.year < start_year:
            continue
        if end_year is not None and source.year > end_year:
            continue
        result.append(source)
    return result


def download_pdf(source: LetterSource, output_dir: Path, overwrite: bool) -> Path:
    pdf_dir = output_dir / "pdf"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = pdf_dir / f"{source.year}_jpmorgan_chase_dimon_shareholder_letter.pdf"
    if pdf_path.exists() and not overwrite:
        return pdf_path

    data = request_bytes(source.pdf_url, timeout=90)
    pdf_path.write_bytes(data)
    return pdf_path


def extract_pdf_text(pdf_path: Path) -> str:
    try:
        import fitz  # PyMuPDF

        doc = fitz.open(str(pdf_path))
        page_texts = []
        for page_num, page in enumerate(doc, start=1):
            page_texts.append(f"\n\n--- Page {page_num} ---\n\n{page.get_text() or ''}")
        doc.close()
        return "\n".join(page_texts)
    except ImportError:
        pass
    except Exception as exc:
        print(f"PyMuPDF extraction failed for {pdf_path.name}; falling back to pypdf: {exc}")

    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "Missing PDF extraction dependency. Install pypdf with "
            "`python -m pip install pypdf`, or install PyMuPDF with "
            "`python -m pip install pymupdf`."
        ) from exc

    reader = PdfReader(str(pdf_path))
    page_texts: list[str] = []
    for page_num, page in enumerate(reader.pages, start=1):
        extracted = page.extract_text() or ""
        page_texts.append(f"\n\n--- Page {page_num} ---\n\n{extracted}")
    return "\n".join(page_texts)


def clean_pdf_text(text: str) -> str:
    replacements = {
        "\u0000": "",
        "\u0001": "",
        "\u0002": "",
        "\u0003": "",
        "\u0004": "",
        "\u0005": "",
        "\u0006": "",
        "\u0007": "",
        "\u0008": "",
        "\u000b": "",
        "\u000c": "\n",
        "\u000e": "",
        "\u000f": "",
        "\u0010": "",
        "\u0011": "",
        "\u0012": "",
        "\u0013": "",
        "\u0014": "",
        "\u0015": "",
        "\u0016": "",
        "\u0017": "",
        "\u0018": "",
        "\u0019": "",
        "\u001a": "",
        "\u001b": "",
        "\u001c": "",
        "\u001d": "",
        "\u001e": "",
        "\u001f": "",
        "\u00ad": "",
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)

    for digit in range(10):
        text = text.replace(chr(0xF730 + digit), str(digit))

    text = re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def trim_special_cases(year: int, text: str) -> str:
    if year != 2005:
        return text

    markers = [
        r"Letter\s+from\s+James\s+Dimon,?\s+Chief\s+Executive\s+Officer",
        r"(?:T|t)?his\s+is\s+my\s+first\s+letter\s+to\s+you\s+as\s+the\s+CEO\s+of\s+JPMorgan\s+Chase",
    ]
    starts = []
    for pattern in markers:
        match = re.search(pattern, text, flags=re.I | re.S)
        if match:
            starts.append(match.start())
    if not starts:
        return text

    text = text[min(starts) :].lstrip()
    if text.startswith("his is my first letter"):
        text = "T" + text
    return text


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_text_outputs(source: LetterSource, output_dir: Path, text: str) -> tuple[Path, Path]:
    txt_dir = output_dir / "txt"
    md_dir = output_dir / "markdown" / "by_year"
    txt_dir.mkdir(parents=True, exist_ok=True)
    md_dir.mkdir(parents=True, exist_ok=True)

    txt_path = txt_dir / f"{source.year}_jpmorgan_chase_dimon_shareholder_letter.txt"
    md_path = md_dir / f"{source.year}_jpmorgan_chase_dimon_shareholder_letter.md"

    txt_header = (
        f"JPMorgan Chase Jamie Dimon Shareholder Letter - {source.year}\n"
        f"Source PDF: {source.pdf_url}\n"
        f"Discovered from: {source.discovered_from}\n\n"
    )
    txt_path.write_text(txt_header + text, encoding="utf-8")

    md_header = (
        f"# JPMorgan Chase Jamie Dimon Shareholder Letter - {source.year}\n\n"
        f"- Source PDF: {source.pdf_url}\n"
        f"- Discovered from: {source.discovered_from}\n\n"
    )
    md_path.write_text(md_header + text, encoding="utf-8")
    return txt_path, md_path


def write_manifest(output_dir: Path, rows: list[ManifestRow]) -> None:
    metadata_dir = output_dir / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    csv_path = metadata_dir / "manifest.csv"
    json_path = metadata_dir / "manifest.json"

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(asdict(rows[0]).keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))

    json_path.write_text(
        json.dumps([asdict(row) for row in rows], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_combined_markdown(
    output_dir: Path, sources: list[LetterSource], text_by_year: dict[int, str]
) -> None:
    combined_dir = output_dir / "combined"
    combined_dir.mkdir(parents=True, exist_ok=True)
    combined = combined_dir / "all_jpmorgan_chase_dimon_shareholder_letters.md"
    generated_at = datetime.now(timezone.utc).isoformat()

    parts = [
        "# Jamie Dimon JPMorgan Chase Shareholder Letters",
        "",
        f"Generated at: {generated_at}",
        f"Official source index: {ANNUAL_REPORT_URL}",
        "",
    ]
    for source in sources:
        parts.extend(
            [
                "---",
                "",
                f"## {source.year}",
                "",
                f"Source PDF: {source.pdf_url}",
                "",
                text_by_year[source.year].strip(),
                "",
            ]
        )

    combined.write_text("\n".join(parts), encoding="utf-8")


def write_readme(output_dir: Path, sources: list[LetterSource]) -> None:
    years = f"{sources[0].year}-{sources[-1].year}" if sources else "none"
    readme = output_dir / "README.md"
    readme.write_text(
        "\n".join(
            [
                "# JPMorgan Chase Dimon Shareholder Letters",
                "",
                f"Years collected: {years}",
                f"Official source index: {ANNUAL_REPORT_URL}",
                "",
                "Files in this folder:",
                "",
                "- `pdf/`: downloaded source PDFs",
                "- `txt/`: extracted plain text, one file per year",
                "- `markdown/by_year/`: extracted Markdown wrapper, one file per year",
                "- `combined/all_jpmorgan_chase_dimon_shareholder_letters.md`: all letters combined",
                "- `metadata/manifest.csv` and `metadata/manifest.json`: source URL, file size, checksum, and text length",
                "",
                "PDF extraction uses PyMuPDF when installed, otherwise pypdf.",
                "",
                "Note: the 2005 PDF contains both William B. Harrison Jr. and James Dimon letters; "
                "the extracted text output trims it to the James Dimon portion.",
                "",
            ]
        ),
        encoding="utf-8",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download and extract Jamie Dimon's JPMorgan Chase shareholder letters."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("jpm_dimon_shareholder_letters"),
        help="Output folder. Default: jpm_dimon_shareholder_letters",
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=2005,
        help="First annual-report year to collect. Default: 2005",
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=None,
        help="Last annual-report year to collect. Default: newest discovered year",
    )
    parser.add_argument(
        "--index-url",
        default=ANNUAL_REPORT_URL,
        help="JPMorgan Chase annual report index URL.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Re-download existing PDF files.",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.25,
        help="Seconds to sleep between PDF downloads. Default: 0.25",
    )
    parser.add_argument(
        "--debug-links",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = args.out.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Discovering letter PDFs from {args.index_url}")
    sources = discover_letter_sources(args.index_url, debug_links=args.debug_links)
    sources = filter_years(sources, args.start_year, args.end_year)
    if not sources:
        print("No letter PDFs found. The page structure may have changed.", file=sys.stderr)
        return 1

    print(
        f"Found {len(sources)} letter PDFs: "
        f"{sources[0].year}-{sources[-1].year}"
    )

    manifest_rows: list[ManifestRow] = []
    text_by_year: dict[int, str] = {}

    for source in sources:
        print(f"[{source.year}] Downloading PDF")
        pdf_path = download_pdf(source, output_dir, overwrite=args.overwrite)

        print(f"[{source.year}] Extracting text")
        raw_text = extract_pdf_text(pdf_path)
        text = clean_pdf_text(trim_special_cases(source.year, raw_text))
        txt_path, md_path = write_text_outputs(source, output_dir, text)
        text_by_year[source.year] = text

        manifest_rows.append(
            ManifestRow(
                year=source.year,
                pdf_url=source.pdf_url,
                pdf_file=pdf_path.relative_to(output_dir).as_posix(),
                txt_file=txt_path.relative_to(output_dir).as_posix(),
                md_file=md_path.relative_to(output_dir).as_posix(),
                bytes=pdf_path.stat().st_size,
                sha256=sha256_file(pdf_path),
                text_chars=len(text),
            )
        )
        time.sleep(args.sleep)

    write_combined_markdown(output_dir, sources, text_by_year)
    write_manifest(output_dir, manifest_rows)
    write_readme(output_dir, sources)

    print(f"Done. Output folder: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
