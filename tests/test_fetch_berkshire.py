"""Tests for the Berkshire downloader.

Everything here runs offline against fakes. Fixtures are synthetic on purpose:
no real letter text may live in this repository.
"""
from __future__ import annotations

import datetime as dt

import pytest

from shareholder_letters import fetch_berkshire as fb


class FakeResponse:
    def __init__(self, status=200, content=b""):
        self.status_code = status
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"{self.status_code} error")


# A stand-in letter page. It only needs the company name, which every real page carries.
LETTER_PAGE = b"<html><body><p>Berkshire Hathaway Inc.</p><p>hello world</p></body></html>"


class FakeSite:
    """Stands in for requests.Session against berkshirehathaway.com."""

    def __init__(self, pages):
        self.pages = pages
        self.requested = []

    def get(self, url, timeout=None):
        self.requested.append(url)
        return self.pages.get(url, FakeResponse(404))


# --- catalogue ---------------------------------------------------------------
def test_letter_sources_follow_the_site_naming():
    by_year = {s.year: s for s in fb.letter_sources(1977, 2025)}
    assert len(by_year) == 49
    assert by_year[1977].url.endswith("/letters/1977.html") and by_year[1977].kind == "html"
    assert by_year[1997].kind == "html"
    assert by_year[1998].url.endswith("/letters/1998pdf.pdf")
    assert by_year[1999].url.endswith("/letters/final1999pdf.pdf")
    assert by_year[2002].url.endswith("/letters/2002pdf.pdf")
    assert by_year[2003].url.endswith("/letters/2003ltr.pdf")
    assert by_year[2025].url.endswith("/letters/2025ltr.pdf") and by_year[2025].kind == "pdf"


def test_letter_sources_clamps_and_defaults():
    assert fb.letter_sources(1900, 1978)[0].year == 1977
    assert fb.letter_sources(2030, 2020) == []
    assert fb.default_end_year(dt.date(2027, 1, 15)) == 2026


# --- HTML -> text ------------------------------------------------------------
def test_html_to_text_keeps_pre_layout_and_drops_markup():
    raw = (
        b"<html><head><title>T</title><script>track()</script></head><body>"
        b"<p>First   paragraph\nwraps \x93quoted\x94 here.<P>Second<br>line"
        b"<pre>Col A     Col B\n  1         2\n</pre>"
        b"<table><tr><td>x</td><td>y</td></tr><tr><td>z</td><td>w</td></tr></table>"
        b"</body></html>"
    )
    text = fb.html_to_text(raw)
    assert "track()" not in text and "<" not in text
    assert "First paragraph wraps “quoted” here." in text  # cp1252 quotes decoded
    assert "Second\nline" in text
    assert "Col A     Col B\n  1         2" in text  # alignment preserved
    assert "x\ty" in text and "z\tw" in text
    assert "\n\n\n" not in text and not any(c in text for c in "\x00\x01\x02\x03")


def test_html_to_text_handles_br_and_nesting_inside_pre():
    assert fb.html_to_text(b"<body><pre>line1<br>line2\nline3</pre></body>") == "line1\nline2\nline3\n"
    # An unclosed <pre> makes the parser nest the next one; that must not raise or lose text.
    assert fb.html_to_text(b"<body><pre>AAA\n<pre>BBB\n</pre>tail</body>") == "AAA\nBBB\ntail\n"


# --- download ----------------------------------------------------------------
def test_download_writes_originals_and_text_then_skips(tmp_path):
    sources = fb.letter_sources(1997, 1998)
    site = FakeSite({
        sources[0].url: FakeResponse(content=LETTER_PAGE),
        sources[1].url: FakeResponse(content=b"%PDF-1.4 fake"),
    })
    letters, failed = fb.download_letters(sources, tmp_path, session=site, sleep=lambda s: None)

    assert failed == [] and [l.year for l in letters] == [1997, 1998]
    assert letters[0].original.suffix == ".html" and letters[0].text.suffix == ".txt"
    text = letters[0].text.read_text(encoding="utf-8")
    assert text.startswith("Berkshire Hathaway Inc. - 1997") and sources[0].url in text and "hello world" in text
    assert letters[1].original.read_bytes() == b"%PDF-1.4 fake"
    assert letters[1].text is None  # PDFs are kept as published; no text copy

    fb.download_letters(sources, tmp_path, session=site, sleep=lambda s: None)
    assert len(site.requested) == 2  # second run touched the network zero times


def test_download_rejects_non_pdf_and_leaves_no_file(tmp_path):
    source = fb.letter_sources(2010, 2010)[0]
    site = FakeSite({source.url: FakeResponse(content=b"<html>blocked</html>")})
    letters, failed = fb.download_letters([source], tmp_path, session=site, sleep=lambda s: None)
    assert letters == [] and failed == [2010]
    assert not list(tmp_path.rglob("*.pdf")) and not list(tmp_path.rglob("*.part"))


def test_download_rejects_an_error_page_served_as_html(tmp_path):
    source = fb.letter_sources(1977, 1977)[0]
    site = FakeSite({source.url: FakeResponse(content=b"<html><body>Access blocked by proxy</body></html>")})
    letters, failed = fb.download_letters([source], tmp_path, session=site, sleep=lambda s: None)
    assert letters == [] and failed == [1977]
    assert not list(tmp_path.rglob("*.html"))  # nothing saved, so the next run tries again


def test_one_failed_conversion_does_not_stop_the_other_years(tmp_path, monkeypatch):
    sources = fb.letter_sources(1995, 1997)
    site = FakeSite({s.url: FakeResponse(content=LETTER_PAGE) for s in sources})
    real, calls = fb.html_to_text, []

    def flaky(raw):
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("cannot parse")
        return real(raw)

    monkeypatch.setattr(fb, "html_to_text", flaky)
    letters, failed = fb.download_letters(sources, tmp_path, session=site, sleep=lambda s: None)
    assert [l.year for l in letters] == [1996, 1997] and failed == [1995]


def test_download_treats_unpublished_future_year_as_not_a_failure(tmp_path):
    future = fb.LAST_VERIFIED_YEAR + 1
    letters, failed = fb.download_letters(
        fb.letter_sources(future, future), tmp_path, session=FakeSite({}), sleep=lambda s: None
    )
    assert letters == [] and failed == []


def test_download_offline_uses_only_local_files(tmp_path):
    sources = fb.letter_sources(2010, 2011)
    (tmp_path / "original").mkdir()
    (tmp_path / "original" / "2010_berkshire_letter.pdf").write_bytes(b"%PDF-1.4")
    site = FakeSite({})
    letters, failed = fb.download_letters(sources, tmp_path, session=site, offline=True, sleep=lambda s: None)
    assert [l.year for l in letters] == [2010] and failed == [] and site.requested == []


# --- command line ------------------------------------------------------------
def test_main_downloads_into_the_chosen_folder(monkeypatch, tmp_path, capsys):
    seen = {}

    def fake_download(sources, out_dir, *, offline=False, **kwargs):
        seen.update(out=out_dir, offline=offline, years=[s.year for s in sources])
        return [], []

    monkeypatch.setattr(fb, "download_letters", fake_download)
    assert fb.main(["--out", str(tmp_path), "--end-year", "1978", "--skip-download"]) == 0
    assert seen == {"out": tmp_path, "offline": True, "years": [1977, 1978]}
    assert str(tmp_path.resolve()) in capsys.readouterr().out


def test_main_exit_code_reports_failed_years(monkeypatch, tmp_path):
    monkeypatch.setattr(fb, "download_letters", lambda *a, **k: ([], [1999]))
    assert fb.main(["--out", str(tmp_path)]) == 1
    assert fb.main(["--start-year", "2030", "--end-year", "2020"]) == 2  # empty range


def test_removed_notebook_option_is_rejected_not_ignored(tmp_path):
    with pytest.raises(SystemExit) as err:
        fb.main(["--out", str(tmp_path), "--notebook"])
    assert err.value.code == 2  # argparse: unrecognized argument


def test_entry_point_accepts_the_old_subcommand_spelling(monkeypatch):
    from shareholder_letters import __main__ as cli

    calls = []
    monkeypatch.setattr(fb, "main", lambda argv: calls.append(argv) or 0)
    assert cli.main(["--skip-download"]) == 0
    assert cli.main(["berkshire", "--skip-download"]) == 0
    assert calls == [["--skip-download"], ["--skip-download"]]
