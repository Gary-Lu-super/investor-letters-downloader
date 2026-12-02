"""Tests for the Berkshire downloader and the Gemini Notebook client.

Everything here runs offline against fakes. Fixtures are synthetic on purpose:
no real letter text may live in this repository.
"""
from __future__ import annotations

import datetime as dt
import json

import pytest

from shareholder_letters import fetch_berkshire as fb


class FakeResponse:
    def __init__(self, status=200, content=b"", payload=None):
        self.status_code = status
        self.content = json.dumps(payload).encode() if payload is not None else content
        self.reason = "reason"

    @property
    def text(self):
        return self.content.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.content)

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


class FakeAPI:
    """Stands in for requests.Session against the notebook API: replays queued responses."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, headers=None, timeout=None, **kwargs):
        self.calls.append({"method": method, "url": url, "headers": headers, **kwargs})
        return self.responses.pop(0)


def make_client(responses, project=None):
    api = FakeAPI(responses)
    sleeps = []
    client = fb.NotebookClient(lambda: "tok", project, session=api, sleep=sleeps.append)
    return client, api, sleeps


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
    assert letters[0].mime_type == "text/plain" and letters[0].upload_path.suffix == ".txt"
    text = letters[0].upload_path.read_text(encoding="utf-8")
    assert text.startswith("Berkshire Hathaway Inc. - 1997") and sources[0].url in text and "hello world" in text
    assert letters[1].mime_type == "application/pdf" and letters[1].upload_path == letters[1].original
    assert letters[1].display_name == "1998 Berkshire Hathaway Shareholder Letter"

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


# --- notebook client ---------------------------------------------------------
def test_upload_source_request_shape(tmp_path):
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF-1.4 data")
    client, api, _ = make_client(
        [FakeResponse(payload={"source": {"name": "notebooks/n/sources/s", "state": "PROCESSING"}})],
        project="my-proj",
    )
    source = client.upload_source("notebooks/n", "2010 Berkshire & Co Letter", pdf, "application/pdf")

    call = api.calls[0]
    assert source["name"] == "notebooks/n/sources/s"
    assert call["method"] == "POST"
    assert call["url"] == (
        "https://notebook.googleapis.com/upload/v1/notebooks/n/sources:upload"
        "?uploadType=media&source.displayName=2010%20Berkshire%20%26%20Co%20Letter"
    )
    assert call["headers"] == {
        "Authorization": "Bearer tok", "x-goog-user-project": "my-proj", "Content-Type": "application/pdf",
    }
    assert call["data"] == b"%PDF-1.4 data"


def test_add_text_source_request_shape():
    client, api, _ = make_client([FakeResponse(payload={"name": "notebooks/n/sources/s"})])
    client.add_text_source("notebooks/n", "Title", "body")
    call = api.calls[0]
    assert call["url"] == "https://notebook.googleapis.com/v1/notebooks/n/sources"
    assert call["json"] == {"display_name": "Title", "mime_type": "text/plain", "text_content": {"content": "body"}}
    assert "x-goog-user-project" not in call["headers"]  # only sent when a project is configured


def test_write_is_retried_on_429_using_retry_info():
    rate_limited = FakeResponse(429, payload={"error": {"code": 429, "details": [
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "3s"}]}})
    client, api, sleeps = make_client([rate_limited, FakeResponse(payload={"name": "notebooks/n"})])
    assert client.create_notebook("T") == {"name": "notebooks/n"}
    assert len(api.calls) == 2 and sleeps == [3.5]


def test_write_is_not_retried_on_server_error_but_read_is():
    client, api, _ = make_client([FakeResponse(503, payload={"error": {"message": "unavailable"}})])
    with pytest.raises(fb.NotebookAPIError) as err:
        client.create_notebook("T")  # could have been created: a blind retry risks a duplicate
    assert err.value.status == 503 and len(api.calls) == 1

    client, api, sleeps = make_client([FakeResponse(503), FakeResponse(payload={"name": "notebooks/n"})])
    assert client.get_notebook("notebooks/n") == {"name": "notebooks/n"}
    assert len(api.calls) == 2 and len(sleeps) == 1


def test_token_provider_failure_is_a_readable_fatal_error():
    def expired():
        raise RuntimeError("invalid_grant: Token has been expired or revoked.")

    client = fb.NotebookClient(expired, session=FakeAPI([]))
    with pytest.raises(fb.NotebookAPIError, match="could not get an access token") as err:
        client.list_owned_notebooks()
    assert err.value.fatal and "invalid_grant" in str(err.value)


def test_setup_error_from_token_provider_is_not_swallowed():
    def needs_setup():
        raise fb.SetupError("sign in again")

    with pytest.raises(fb.SetupError):
        fb.NotebookClient(needs_setup, session=FakeAPI([])).list_owned_notebooks()


def test_list_follows_pagination():
    client, api, _ = make_client([
        FakeResponse(payload={"sources": [{"name": "a"}], "nextPageToken": "p2"}),
        FakeResponse(payload={"sources": [{"name": "b"}]}),
    ])
    assert [s["name"] for s in client.list_sources("notebooks/n")] == ["a", "b"]
    assert api.calls[1]["params"]["pageToken"] == "p2"


@pytest.mark.parametrize("status,error,expected", [
    (403, {"message": "denied", "details": [{"reason": "WORKSPACE_ACCOUNT_NOT_SUPPORTED"}]}, "personal Google account"),
    (404, {"message": "Account not found for user."}, "Sign in to https://notebook.google.com/"),
    (403, {"message": "insufficient scopes"}, "auth/notebook scope"),
])
def test_errors_explain_the_fix(status, error, expected):
    client, _, _ = make_client([FakeResponse(status, payload={"error": error})])
    with pytest.raises(fb.NotebookAPIError, match=expected):
        client.create_notebook("T")


# --- sync --------------------------------------------------------------------
def _letters(tmp_path):
    txt = tmp_path / "1977.txt"
    txt.write_text("old letter", encoding="utf-8")
    pdf = tmp_path / "2010.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    pdf2 = tmp_path / "2011.pdf"
    pdf2.write_bytes(b"%PDF-1.4")
    return [
        fb.LocalLetter(1977, "u", txt, txt, "text/plain"),
        fb.LocalLetter(2010, "u", pdf, pdf, "application/pdf"),
        fb.LocalLetter(2011, "u", pdf2, pdf2, "application/pdf"),
    ]


def test_sync_reuses_notebook_skips_present_and_reports_failures(tmp_path):
    letters = _letters(tmp_path)
    title = fb.DEFAULT_NOTEBOOK_TITLE
    client, api, sleeps = make_client([
        # list owned notebooks -> reuse the matching one
        FakeResponse(payload={"notebooks": [{"name": "notebooks/other", "displayName": "Other"},
                                            {"name": "notebooks/n", "displayName": title}]}),
        # existing sources: 2010 is there; 1977 failed earlier so it is uploaded again
        FakeResponse(payload={"sources": [
            {"name": "notebooks/n/sources/old1", "displayName": letters[1].display_name, "state": "ACTIVE"},
            {"name": "notebooks/n/sources/old2", "displayName": letters[0].display_name, "state": "FAILED"}]}),
        FakeResponse(payload={"name": "notebooks/n/sources/t1", "state": "PROCESSING"}),             # 1977 inline text
        FakeResponse(payload={"source": {"name": "notebooks/n/sources/p1", "state": "PROCESSING"}}),  # 2011 upload
        # polling
        FakeResponse(payload={"sources": [
            {"name": "notebooks/n/sources/t1", "state": "ACTIVE"},
            {"name": "notebooks/n/sources/p1", "state": "FAILED", "error": {"code": 13, "message": "boom"}}]}),
    ])
    result = fb.sync_to_notebook(client, letters, sleep=sleeps.append)

    assert result.notebook["name"] == "notebooks/n"
    assert result.skipped == [letters[1].display_name]
    assert result.added == [letters[0].display_name]
    assert result.failed == {letters[2].display_name: "boom"}
    assert not result.ok and result.still_processing == []
    posts = [c for c in api.calls if c["method"] == "POST"]
    assert len(posts) == 2
    assert posts[0]["json"]["text_content"]["content"] == "old letter"
    assert ":upload?" in posts[1]["url"]
    assert sleeps == [fb.SOURCE_ADD_INTERVAL]  # paced between the two adds, under 20/minute


def test_sync_creates_notebook_when_none_matches(tmp_path):
    letters = _letters(tmp_path)[1:2]
    client, api, _ = make_client([
        FakeResponse(payload={"notebooks": []}),
        FakeResponse(payload={"name": "notebooks/new", "displayName": "Mine"}),
        FakeResponse(payload={}),  # no sources yet
        FakeResponse(payload={"source": {"name": "notebooks/new/sources/p1"}}),
    ])
    result = fb.sync_to_notebook(client, letters, title="Mine", wait=False)
    assert api.calls[1]["json"] == {"display_name": "Mine"}
    assert result.ok and result.added == [letters[0].display_name]


def test_sync_stops_after_an_auth_error(tmp_path):
    letters = _letters(tmp_path)
    client, api, _ = make_client([
        FakeResponse(payload={"name": "notebooks/n"}),  # --notebook-id lookup
        FakeResponse(payload={}),
        FakeResponse(403, payload={"error": {"message": "denied"}}),
    ])
    result = fb.sync_to_notebook(client, letters, notebook_name="n", wait=False, sleep=lambda s: None)
    assert api.calls[0]["url"].endswith("/v1/notebooks/n")
    assert list(result.failed) == [letters[0].display_name] and len(api.calls) == 3


def test_sync_stops_the_batch_when_429_outlasts_retries(tmp_path):
    """A full notebook answers 429 like a rate limit; do not burn a minute of retries per letter."""
    letters = _letters(tmp_path)
    full = FakeResponse(429, payload={"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "exhausted"}})
    client, api, sleeps = make_client([
        FakeResponse(payload={"name": "notebooks/n"}),
        FakeResponse(payload={}),
        *[full] * (1 + 5),  # first letter: one try plus max_retries
    ])
    result = fb.sync_to_notebook(client, letters, notebook_name="n", wait=False, sleep=lambda s: None)

    assert len([c for c in api.calls if c["method"] == "POST"]) == 6  # the other two letters were never sent
    assert list(result.failed) == [letters[0].display_name]
    assert "source limit" in result.failed[letters[0].display_name]
    assert result.not_attempted == [letters[1].display_name, letters[2].display_name]


def test_sync_reports_earlier_uploads_when_auth_dies_mid_batch(tmp_path):
    letters = _letters(tmp_path)
    denied = FakeResponse(401, payload={"error": {"message": "token expired"}})
    client, api, _ = make_client([
        FakeResponse(payload={"name": "notebooks/n"}),
        FakeResponse(payload={}),
        FakeResponse(payload={"name": "notebooks/n/sources/t1"}),  # 1977 goes through
        denied,                                                    # 2010 is refused
        denied,                                                    # ...and so is the status poll
    ])
    result = fb.sync_to_notebook(client, letters, notebook_name="n", sleep=lambda s: None)  # must not raise

    assert result.added == [letters[0].display_name]
    assert list(result.failed) == [letters[1].display_name]
    assert result.not_attempted == [letters[2].display_name]
    assert result.still_processing == [letters[0].display_name]  # could not be confirmed
    assert not result.ok


def test_wait_until_processed_times_out_with_pending():
    client, _, _ = make_client([FakeResponse(payload={"sources": [{"name": "a", "state": "PROCESSING"}]})] * 2)
    ticks = iter([0.0, 5.0, 999.0])
    finished, pending = fb.wait_until_processed(
        client, "notebooks/n", ["a"], timeout=10, sleep=lambda s: None, clock=lambda: next(ticks)
    )
    assert finished == {} and pending == {"a"}


# --- auth selection ----------------------------------------------------------
def test_build_auth_prefers_env_token(monkeypatch, tmp_path):
    monkeypatch.setenv(fb.ACCESS_TOKEN_ENV, "env-token")
    monkeypatch.setenv(fb.PROJECT_ENV, "env-proj")
    provider, project = fb.build_auth(None, tmp_path / "cache.json", None)
    assert provider() == "env-token" and project == "env-proj"


def test_oauth_client_ignores_project_from_environment(monkeypatch, tmp_path):
    """The client's token is tied to its own project; an unrelated env project would cause 403s."""
    secret = tmp_path / "client_secret.json"
    secret.write_text("{}", encoding="utf-8")
    monkeypatch.delenv(fb.ACCESS_TOKEN_ENV, raising=False)
    monkeypatch.setenv(fb.PROJECT_ENV, "unrelated-work-project")
    monkeypatch.setattr(fb, "_oauth_token_provider", lambda secret, cache: (lambda: "oauth-token"))

    assert fb.build_auth(secret, tmp_path / "cache.json", None)[1] is None
    assert fb.build_auth(secret, tmp_path / "cache.json", "explicit")[1] == "explicit"


def test_gcloud_credentials_take_project_from_flag_then_env_then_adc(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no client_secret.json here, so the gcloud path is used
    monkeypatch.delenv(fb.ACCESS_TOKEN_ENV, raising=False)
    monkeypatch.setattr(fb, "_adc_token_provider", lambda: ((lambda: "adc-token"), "adc-proj"))
    cache = tmp_path / "cache.json"

    monkeypatch.delenv(fb.PROJECT_ENV, raising=False)
    assert fb.build_auth(None, cache, None)[1] == "adc-proj"
    monkeypatch.setenv(fb.PROJECT_ENV, "env-proj")
    assert fb.build_auth(None, cache, None)[1] == "env-proj"
    assert fb.build_auth(None, cache, "flag-proj")[1] == "flag-proj"


def test_malformed_client_secret_is_a_setup_error_not_a_traceback(monkeypatch, tmp_path):
    pytest.importorskip("google_auth_oauthlib")  # exercises the real library; needs the notebook extra
    secret = tmp_path / "client_secret.json"
    secret.write_text("{not json", encoding="utf-8")
    monkeypatch.delenv(fb.ACCESS_TOKEN_ENV, raising=False)
    with pytest.raises(fb.SetupError, match="not a usable OAuth client file"):
        fb.build_auth(secret, tmp_path / "cache.json", None)


def test_failed_sign_in_is_a_setup_error_not_a_traceback(monkeypatch, tmp_path):
    flow_module = pytest.importorskip("google_auth_oauthlib.flow")

    class DeniedFlow:
        @classmethod
        def from_client_secrets_file(cls, *args, **kwargs):
            return cls()

        def run_local_server(self, **kwargs):
            raise RuntimeError("access_denied")

    monkeypatch.setattr(flow_module, "InstalledAppFlow", DeniedFlow)
    monkeypatch.delenv(fb.ACCESS_TOKEN_ENV, raising=False)
    secret = tmp_path / "client_secret.json"
    secret.write_text("{}", encoding="utf-8")
    with pytest.raises(fb.SetupError, match="Test users"):
        fb.build_auth(secret, tmp_path / "cache.json", None)


def test_build_auth_reports_missing_client_secret(monkeypatch, tmp_path):
    monkeypatch.delenv(fb.ACCESS_TOKEN_ENV, raising=False)
    with pytest.raises(fb.SetupError, match="not found"):
        fb.build_auth(tmp_path / "nope.json", tmp_path / "cache.json", None)


# --- command line ------------------------------------------------------------
def test_default_run_only_downloads_and_never_touches_google(monkeypatch, tmp_path):
    seen = {}

    def fake_download(sources, out_dir, *, offline=False, **kwargs):
        seen["out"], seen["offline"] = out_dir, offline
        return [], []

    monkeypatch.setattr(fb, "download_letters", fake_download)
    monkeypatch.setattr(fb, "build_auth", lambda *a, **k: pytest.fail("no Google auth without --notebook"))
    assert fb.main(["--out", str(tmp_path), "--end-year", "1978"]) == 0
    assert seen == {"out": tmp_path, "offline": False}


def test_entry_point_accepts_the_old_subcommand_spelling(monkeypatch):
    from shareholder_letters import __main__ as cli

    calls = []
    monkeypatch.setattr(fb, "main", lambda argv: calls.append(argv) or 0)
    assert cli.main(["--notebook"]) == 0
    assert cli.main(["berkshire", "--notebook"]) == 0
    assert calls == [["--notebook"], ["--notebook"]]
