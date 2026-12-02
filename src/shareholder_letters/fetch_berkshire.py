#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Berkshire Hathaway shareholder letters -> local files (-> optionally NotebookLM).

Downloads the Chairman's letters (1977 - latest) from berkshirehathaway.com to a
local, git-ignored folder. That is all it does by default. With --notebook it
also adds the downloaded files as sources to a notebook through Google's
official Gemini Notebook API (the product formerly called NotebookLM).

Usage:
  python -m shareholder_letters                              # download to data/berkshire/
  python -m shareholder_letters --notebook                   # download, then add to a notebook
  python -m shareholder_letters --skip-download --notebook   # add already-downloaded files

The letters are copyrighted by their author. This tool only fetches them from
the official site onto your own machine; it never redistributes them, and the
download folder must stay out of version control. See README.md.

Dependencies:
  pip install requests beautifulsoup4
  pip install google-auth-oauthlib     # only for --notebook
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import sys
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional
from urllib.parse import quote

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

# === Gemini Notebook API (https://developers.google.com/notebook) ===========
NOTEBOOK_API_ROOT = "https://notebook.googleapis.com/v1"
NOTEBOOK_UPLOAD_ROOT = "https://notebook.googleapis.com/upload/v1"
NOTEBOOK_SCOPE = "https://www.googleapis.com/auth/notebook"
NOTEBOOK_WEB_URL = "https://notebook.google.com/"
DEFAULT_NOTEBOOK_TITLE = "Berkshire Hathaway Shareholder Letters"
FREE_TIER_MAX_SOURCES = 50
MAX_INLINE_TEXT_BYTES = 1_000_000  # text_content limit; larger text goes through upload
MAX_UPLOAD_BYTES = 200 * 1024 * 1024
# CreateSource and UploadSource are each limited to 20 per minute per user.
SOURCE_ADD_INTERVAL = 3.2
ACCESS_TOKEN_ENV = "NOTEBOOK_ACCESS_TOKEN"
PROJECT_ENV = "GOOGLE_CLOUD_PROJECT"
CLIENT_SECRET_CANDIDATES = ("client_secret.json", "credentials.json")
DEFAULT_TOKEN_CACHE = Path.home() / ".config" / "shareholder-letters" / "notebook_token.json"


# === Letter catalogue =======================================================
@dataclass(frozen=True)
class LetterSource:
    """Where one year's letter lives on berkshirehathaway.com."""

    year: int
    url: str
    kind: str  # "html" or "pdf"


@dataclass(frozen=True)
class LocalLetter:
    """A downloaded letter plus the file that is sent to the notebook."""

    year: int
    url: str
    original: Path
    upload_path: Path
    mime_type: str

    @property
    def display_name(self) -> str:
        return f"{self.year} Berkshire Hathaway Shareholder Letter"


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
# The notebook API accepts PDF and plain text but not HTML, so the 1977-1997
# pages are converted. Sentinels mark structure while whitespace is collapsed.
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
        original = out_dir / "original" / f"{stem}.pdf"
        return LocalLetter(source.year, source.url, original, original, "application/pdf")
    return LocalLetter(
        source.year,
        source.url,
        out_dir / "original" / f"{stem}.html",
        out_dir / "text" / f"{stem}.txt",
        "text/plain",
    )


def _ensure_text(source: LetterSource, letter: LocalLetter) -> None:
    if source.kind != "html":
        return
    stale = (
        not letter.upload_path.exists()
        or letter.upload_path.stat().st_mtime < letter.original.stat().st_mtime
    )
    if stale:
        text = _text_header(source) + html_to_text(letter.original.read_bytes())
        _atomic_write(letter.upload_path, text.encode("utf-8"))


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


# === Gemini Notebook API client =============================================
class NotebookAPIError(RuntimeError):
    def __init__(self, status: int, message: str, *, fatal: Optional[bool] = None):
        super().__init__(f"HTTP {status}: {message}" if status else message)
        self.status = status
        # Fatal: the next letter would fail the same way, so a batch stops here.
        # That is bad credentials, a missing notebook, or a 429 that outlasted
        # every retry (the caller only ever sees a 429 once retries are used up).
        self.fatal = status in (401, 403, 404, 429) if fatal is None else fatal


class SetupError(RuntimeError):
    """Authentication is not configured; the message tells the user what to do."""


def _error_message(resp: requests.Response) -> str:
    try:
        error = resp.json().get("error", {})
    except ValueError:
        return (resp.text or resp.reason or "").strip()[:300]
    message = error.get("message", "")
    blob = json.dumps(error)
    if "WORKSPACE_ACCOUNT_NOT_SUPPORTED" in blob:
        message += " (Google Workspace accounts are not supported during the preview; use a personal Google account.)"
    elif resp.status_code == 404 and "Account not found" in message:
        message += f" (Sign in to {NOTEBOOK_WEB_URL} once with this Google account, then retry.)"
    elif resp.status_code in (401, 403):
        message += (
            f" (Check that the token has the {NOTEBOOK_SCOPE} scope, that the Gemini Notebook API is"
            f" enabled in your Google Cloud project, and that --project is set when using gcloud credentials.)"
        )
    elif resp.status_code == 429:
        message += (
            f" (Still refused after retrying. A notebook that has reached its source limit -"
            f" {FREE_TIER_MAX_SOURCES} on free accounts - answers this way too; remove sources in the web app"
            f" or narrow the range with --start-year.)"
        )
    return message or error.get("status", "") or resp.reason


def _retry_delay(resp: Optional[requests.Response], attempt: int) -> float:
    """Honor the server's RetryInfo when present, else exponential backoff with jitter."""
    if resp is not None:
        try:
            for detail in resp.json().get("error", {}).get("details", []):
                match = re.fullmatch(r"([\d.]+)s", str(detail.get("retryDelay", "")))
                if match:
                    return float(match.group(1)) + 0.5
        except ValueError:
            pass
    return min(60.0, 2.0 ** (attempt + 1)) + random.uniform(0, 1)


class NotebookClient:
    """Minimal client for the notebooks and sources resources."""

    def __init__(
        self,
        token_provider: Callable[[], str],
        project: Optional[str] = None,
        *,
        session: Optional[requests.Session] = None,
        sleep: Callable[[float], None] = time.sleep,
        max_retries: int = 5,
    ):
        self._token = token_provider
        self.project = project
        self.session = session or requests.Session()
        self._sleep = sleep
        self.max_retries = max_retries

    def _request(self, method: str, url: str, *, headers: Optional[dict] = None, **kwargs) -> dict:
        # Reads are safe to repeat on any transient error. Writes are repeated
        # only on 429 (the request was rejected, so nothing was created): the
        # API cannot delete, so a blind retry could leave duplicate sources.
        safe = method == "GET"
        attempt = 0
        while True:
            try:
                token = self._token()
            except SetupError:
                raise
            except Exception as exc:  # e.g. google-auth RefreshError; that package is optional, so no narrower type
                raise NotebookAPIError(
                    0,
                    f"could not get an access token ({exc}). Sign in again and retry: delete the token cache,"
                    f" or re-run `gcloud auth application-default login` with the notebook scope.",
                    fatal=True,
                ) from exc
            hdrs = {"Authorization": f"Bearer {token}"}
            if self.project:
                hdrs["x-goog-user-project"] = self.project
            hdrs.update(headers or {})
            resp = None
            try:
                resp = self.session.request(method, url, headers=hdrs, timeout=(15, 300), **kwargs)
            except requests.RequestException as exc:
                if not safe or attempt >= self.max_retries:
                    raise NotebookAPIError(0, f"network error: {exc}") from exc
            if resp is not None:
                transient = resp.status_code == 429 or (safe and resp.status_code >= 500)
                if not transient or attempt >= self.max_retries:
                    if resp.status_code >= 400:
                        raise NotebookAPIError(resp.status_code, _error_message(resp))
                    return resp.json() if resp.content else {}
            self._sleep(_retry_delay(resp, attempt))
            attempt += 1

    def _list(self, url: str, key: str, params: Optional[dict] = None) -> list[dict]:
        items: list[dict] = []
        query = {"pageSize": 100, **(params or {})}
        while True:
            page = self._request("GET", url, params=query)
            items.extend(page.get(key, []))
            if not page.get("nextPageToken"):
                return items
            query["pageToken"] = page["nextPageToken"]

    def list_owned_notebooks(self) -> list[dict]:
        return self._list(f"{NOTEBOOK_API_ROOT}/notebooks", "notebooks", {"filter": "notebook.is_owner = true"})

    def get_notebook(self, name: str) -> dict:
        return self._request("GET", f"{NOTEBOOK_API_ROOT}/{name}")

    def create_notebook(self, title: str) -> dict:
        return self._request("POST", f"{NOTEBOOK_API_ROOT}/notebooks", json={"display_name": title})

    def list_sources(self, notebook: str) -> list[dict]:
        return self._list(f"{NOTEBOOK_API_ROOT}/{notebook}/sources", "sources")

    def add_text_source(self, notebook: str, display_name: str, content: str) -> dict:
        body = {"display_name": display_name, "mime_type": "text/plain", "text_content": {"content": content}}
        return self._request("POST", f"{NOTEBOOK_API_ROOT}/{notebook}/sources", json=body)

    def upload_source(self, notebook: str, display_name: str, path: Path, mime_type: str) -> dict:
        data = Path(path).read_bytes()
        if len(data) > MAX_UPLOAD_BYTES:
            raise NotebookAPIError(0, f"{Path(path).name} exceeds the 200 MiB upload limit")
        # Percent-encode by hand: requests would turn spaces into "+".
        url = (
            f"{NOTEBOOK_UPLOAD_ROOT}/{notebook}/sources:upload"
            f"?uploadType=media&source.displayName={quote(display_name, safe='')}"
        )
        payload = self._request("POST", url, headers={"Content-Type": mime_type}, data=data)
        return payload.get("source", payload)


# === Authentication =========================================================
SETUP_HELP = f"""\
Notebook authentication is not configured. Pick one:

  A) OAuth client (recommended)
     1. https://console.cloud.google.com -> create/select a project
     2. Enable the "Gemini Notebook API" (notebook.googleapis.com)
     3. Google Auth Platform -> Data Access -> add scope {NOTEBOOK_SCOPE}
        and Audience -> Test users -> add your own Google account
     4. Clients -> Create client -> Desktop app -> download the JSON as
        client_secret.json next to where you run this command
        (or pass --client-secret PATH)

  B) gcloud
     gcloud services enable notebook.googleapis.com --project=PROJECT_ID
     gcloud auth application-default login \\
       --scopes=https://www.googleapis.com/auth/cloud-platform,{NOTEBOOK_SCOPE}
     then re-run with --project PROJECT_ID

Use a personal Google account that has opened {NOTEBOOK_WEB_URL} at least once.
Details: docs/notebooklm.md
"""


def _oauth_token_provider(client_secret: Path, token_cache: Path) -> Callable[[], str]:
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    def save(creds) -> None:
        token_cache.parent.mkdir(parents=True, exist_ok=True)
        # Owner-only from the moment it exists: the refresh token grants notebook access.
        fd = os.open(token_cache, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            try:
                os.chmod(token_cache, 0o600)  # also tighten a file left by an older run
            except OSError:
                pass
            fh.write(creds.to_json())

    def login():
        try:
            flow = InstalledAppFlow.from_client_secrets_file(str(client_secret), [NOTEBOOK_SCOPE])
        except (ValueError, KeyError, OSError) as exc:
            raise SetupError(
                f"{client_secret} is not a usable OAuth client file ({exc}).\n"
                "Download it again: Google Cloud Console -> Google Auth Platform -> Clients -> your Desktop app client."
            ) from exc
        try:
            return flow.run_local_server(port=0)
        except Exception as exc:  # consent refused, browser closed, local port blocked...
            raise SetupError(
                f"Google sign-in did not complete: {exc}\n"
                "If Google reports that the app is blocked, add your account under"
                " Google Auth Platform -> Audience -> Test users (see docs/notebooklm.md)."
            ) from exc

    creds = None
    if token_cache.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token_cache), [NOTEBOOK_SCOPE])
        except ValueError:
            creds = None
    if creds is None or not creds.refresh_token:
        creds = login()
        save(creds)
    state = {"creds": creds}

    def provider() -> str:
        if not state["creds"].valid:
            try:
                state["creds"].refresh(Request())
            except RefreshError:  # revoked or expired grant: ask again
                state["creds"] = login()
            save(state["creds"])
        return state["creds"].token

    return provider


def _adc_token_provider() -> tuple[Callable[[], str], Optional[str]]:
    import google.auth
    from google.auth.exceptions import DefaultCredentialsError
    from google.auth.transport.requests import Request

    try:
        creds, adc_project = google.auth.default(scopes=[NOTEBOOK_SCOPE])
    except DefaultCredentialsError as exc:
        raise SetupError(SETUP_HELP) from exc

    def provider() -> str:
        if not creds.valid:
            creds.refresh(Request())
        return creds.token

    return provider, getattr(creds, "quota_project_id", None) or adc_project


def build_auth(
    client_secret: Optional[Path], token_cache: Path, project: Optional[str]
) -> tuple[Callable[[], str], Optional[str]]:
    """Returns (token provider, quota project). Tries env token, OAuth client, then gcloud ADC."""
    env_project = os.environ.get(PROJECT_ENV)
    env_token = os.environ.get(ACCESS_TOKEN_ENV)
    if env_token:
        return (lambda: env_token), project or env_project

    if client_secret is None:
        client_secret = next((Path(p) for p in CLIENT_SECRET_CANDIDATES if Path(p).exists()), None)
    elif not client_secret.exists():
        raise SetupError(f"OAuth client file not found: {client_secret}")

    try:
        if client_secret is not None:
            # An OAuth client's token already belongs to the client's own project, so the
            # quota-project header is sent only when --project asks for it. Picking up an
            # unrelated GOOGLE_CLOUD_PROJECT from the shell would get every request refused.
            return _oauth_token_provider(client_secret, token_cache), project
        provider, adc_project = _adc_token_provider()
        return provider, project or env_project or adc_project
    except ImportError as exc:
        hint = "Missing Google auth packages. Run:\n  pip install google-auth-oauthlib\n"
        raise SetupError(hint if client_secret is not None else f"{hint}\n{SETUP_HELP}") from exc


# === Sync letters into a notebook ===========================================
@dataclass
class SyncResult:
    notebook: dict
    added: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)  # display name -> reason
    still_processing: list[str] = field(default_factory=list)
    not_attempted: list[str] = field(default_factory=list)  # left over after a fatal error

    @property
    def ok(self) -> bool:
        return not self.failed


def resolve_notebook(client: NotebookClient, title: str, notebook_name: Optional[str] = None) -> dict:
    """Use the named notebook, else reuse an owned notebook with this title, else create one."""
    if notebook_name:
        if not notebook_name.startswith("notebooks/"):
            notebook_name = f"notebooks/{notebook_name}"
        return client.get_notebook(notebook_name)
    matches = [nb for nb in client.list_owned_notebooks() if nb.get("displayName") == title]
    if matches:
        if len(matches) > 1:
            print(f"  [WARN] {len(matches)} notebooks are titled '{title}'; using {matches[0]['name']}"
                  " (pass --notebook-id to choose another)")
        print(f"  [INFO] Reusing notebook '{title}' ({matches[0]['name']})")
        return matches[0]
    notebook = client.create_notebook(title)
    print(f"  [OK] Created notebook '{title}' ({notebook['name']})")
    return notebook


def wait_until_processed(
    client: NotebookClient,
    notebook: str,
    names: Iterable[str],
    *,
    timeout: float = 900.0,
    interval: float = 5.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[dict[str, dict], set[str]]:
    """Poll until each source is ACTIVE or FAILED. Returns (finished, still pending)."""
    pending = set(names)
    finished: dict[str, dict] = {}
    deadline = clock() + timeout
    while pending:
        # One list call covers every source, which keeps polling well inside the read quota.
        for source in client.list_sources(notebook):
            if source.get("name") in pending and source.get("state") in ("ACTIVE", "FAILED"):
                finished[source["name"]] = source
                pending.discard(source["name"])
        if not pending or clock() >= deadline:
            break
        sleep(interval)
    return finished, pending


def sync_to_notebook(
    client: NotebookClient,
    letters: Iterable[LocalLetter],
    *,
    title: str = DEFAULT_NOTEBOOK_TITLE,
    notebook_name: Optional[str] = None,
    wait: bool = True,
    wait_timeout: float = 900.0,
    pace: float = SOURCE_ADD_INTERVAL,
    sleep: Callable[[float], None] = time.sleep,
) -> SyncResult:
    """Add letters the notebook does not have yet. Safe to re-run: existing sources are skipped."""
    letters = list(letters)
    notebook = resolve_notebook(client, title, notebook_name)
    result = SyncResult(notebook)

    existing = client.list_sources(notebook["name"])
    # A FAILED source does not count as present; it is uploaded again.
    present = {s.get("displayName") for s in existing if s.get("state") != "FAILED"}
    todo = [letter for letter in letters if letter.display_name not in present]
    result.skipped = [letter.display_name for letter in letters if letter.display_name in present]
    if result.skipped:
        print(f"  [SKIP] {len(result.skipped)} letters already in the notebook")
    if len(existing) + len(todo) > FREE_TIER_MAX_SOURCES:
        print(f"  [WARN] The notebook would hold {len(existing) + len(todo)} sources; free accounts are"
              f" limited to {FREE_TIER_MAX_SOURCES} per notebook. Narrow the range with --start-year if uploads fail.")

    new_sources: dict[str, str] = {}  # source resource name -> display name
    for index, letter in enumerate(todo):
        if index:
            sleep(pace)
        try:
            content = letter.upload_path.read_text(encoding="utf-8") if letter.mime_type == "text/plain" else None
            if content is not None and len(content.encode("utf-8")) <= MAX_INLINE_TEXT_BYTES:
                source = client.add_text_source(notebook["name"], letter.display_name, content)
            else:
                source = client.upload_source(notebook["name"], letter.display_name, letter.upload_path, letter.mime_type)
            new_sources[source["name"]] = letter.display_name
            result.added.append(letter.display_name)
            print(f"  [UP] {letter.display_name}")
        except (NotebookAPIError, OSError) as exc:
            result.failed[letter.display_name] = str(exc)
            print(f"  [FAIL] {letter.display_name}: {exc}")
            if isinstance(exc, NotebookAPIError) and exc.fatal:
                result.not_attempted = [later.display_name for later in todo[index + 1:]]
                if result.not_attempted:
                    print(f"  [STOP] Not attempting the remaining {len(result.not_attempted)} letters.")
                break

    if wait and new_sources:
        print(f"  [WAIT] Processing {len(new_sources)} new sources...")
        try:
            finished, pending = wait_until_processed(
                client, notebook["name"], new_sources, timeout=wait_timeout, sleep=sleep
            )
        except NotebookAPIError as exc:  # the uploads above still happened: report them
            print(f"  [WARN] Could not confirm processing: {exc}")
            finished, pending = {}, set(new_sources)
        for name, source in finished.items():
            if source.get("state") == "FAILED":
                reason = source.get("error", {}).get("message", "processing failed")
                result.failed[new_sources[name]] = reason
                result.added.remove(new_sources[name])
                print(f"  [FAIL] {new_sources[name]}: {reason}")
        result.still_processing = sorted(new_sources[name] for name in pending)
    return result


# === CLI ====================================================================
def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download Berkshire Hathaway shareholder letters to a local folder. "
                    "Optionally (--notebook) also add them to a Gemini Notebook (NotebookLM) "
                    "notebook through the official API.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR,
                        help=f"Download folder (default: {DEFAULT_OUT_DIR}; keep it out of git)")
    parser.add_argument("--start-year", type=int, default=FIRST_YEAR,
                        help=f"First letter year (default: {FIRST_YEAR})")
    parser.add_argument("--end-year", type=int, default=None,
                        help="Last letter year (default: latest published)")
    parser.add_argument("--skip-download", action="store_true",
                        help="Do not contact berkshirehathaway.com; use files already downloaded")
    parser.add_argument("--notebook", action="store_true",
                        help="Optional: after downloading, also add the letters to a "
                             "Gemini Notebook (NotebookLM) notebook")
    parser.add_argument("--notebook-title", default=DEFAULT_NOTEBOOK_TITLE,
                        help=f"Notebook to reuse or create (default: '{DEFAULT_NOTEBOOK_TITLE}')")
    parser.add_argument("--notebook-id", default=None,
                        help="Add to this existing notebook (notebooks/<id>) instead of matching by title")
    parser.add_argument("--client-secret", type=Path, default=None,
                        help="OAuth client JSON (default: ./client_secret.json or ./credentials.json)")
    parser.add_argument("--token-cache", type=Path, default=DEFAULT_TOKEN_CACHE,
                        help=f"Where to cache the OAuth token (default: {DEFAULT_TOKEN_CACHE})")
    parser.add_argument("--project", default=None,
                        help=f"Google Cloud project billed for quota; needed with gcloud credentials (or set {PROJECT_ENV})")
    parser.add_argument("--no-wait", action="store_true",
                        help="Do not wait for the notebook to finish processing new sources")
    parser.add_argument("--open", action="store_true",
                        help="Open Gemini Notebook in the browser when done")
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
    exit_code = 1 if failed_years else 0

    if not args.notebook:
        return exit_code
    if not letters:
        print("  [ERROR] Nothing to add to the notebook.")
        return 1

    print("\n" + "=" * 55)
    print("  Gemini Notebook (NotebookLM)")
    print("=" * 55)
    try:
        token_provider, project = build_auth(args.client_secret, args.token_cache, args.project)
        client = NotebookClient(token_provider, project)
        result = sync_to_notebook(
            client, letters,
            title=args.notebook_title, notebook_name=args.notebook_id, wait=not args.no_wait,
        )
    except SetupError as exc:
        print(f"\n{exc}")
        return 1
    except NotebookAPIError as exc:
        print(f"  [ERROR] {exc}")
        return 1

    title = result.notebook.get("displayName") or args.notebook_title
    print(f"\n  [DONE] Notebook '{title}' ({result.notebook['name']})")
    print(f"         added {len(result.added)}, already there {len(result.skipped)}, failed {len(result.failed)}"
          + (f", not attempted {len(result.not_attempted)}" if result.not_attempted else ""))
    if result.still_processing:
        print(f"  [INFO] {len(result.still_processing)} sources are still processing; they will finish on their own.")
    if result.failed:
        print("  [INFO] Re-run the same command to retry. Failed sources left in the notebook can only be"
              " removed in the web app (the API cannot delete yet).")
    print(f"  [LINK] Open {NOTEBOOK_WEB_URL} and pick '{title}'")
    if args.open:
        webbrowser.open(NOTEBOOK_WEB_URL)
    return exit_code if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
