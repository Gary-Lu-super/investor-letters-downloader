#!/usr/bin/env python3
"""
Find 2026 YouTube videos featuring Jamie Dimon and collect public captions.

This script does not download video/audio. It gathers video metadata and, when
public transcript/caption data is available, saves it as plain text and Markdown.

Usage:
    python fetch_dimon_2026_youtube.py
    python fetch_dimon_2026_youtube.py --out dimon_2026_youtube --no-search
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


# Seeded from web search on 2026-05-04. The script can also search YouTube.
SEED_VIDEO_URLS = [
    "https://www.youtube.com/watch?v=RVCudH39jIU",  # U.S. Chamber, State of American Business 2026
    "https://www.youtube.com/watch?v=3zfckiyxA74",  # David Rubenstein Show
    "https://www.youtube.com/watch?v=3Ji5E5JL-CM",  # WEF 2026 Davos clip/live
    "https://www.youtube.com/watch?v=FRcl5dv9on8",  # CBS extended interview
    "https://www.youtube.com/watch?v=XaTB4Vcx77I",  # CBS prediction markets clip
    "https://www.youtube.com/watch?v=ndwSflR-t4s",  # NPR Newsmakers
    "https://www.youtube.com/watch?v=W0PGeWc2xkk",  # Quartz annual-letter recap
    "https://www.youtube.com/watch?v=TAjUmj8FJcA",  # Focused Compounding annual-letter discussion
]

SEARCH_QUERIES = [
    "Jamie Dimon 2026 speech",
    "Jamie Dimon 2026 interview",
    "Jamie Dimon 2026 Axios Show",
    "Jamie Dimon 2026 NPR Newsmakers",
    "Jamie Dimon 2026 Norges Bank Investment Management",
    "Jamie Dimon 2026 State of American Business",
    "Jamie Dimon 2026 Davos",
]


@dataclass
class VideoResult:
    video_id: str
    url: str
    title: str = ""
    channel: str = ""
    publish_date: str = ""
    duration_seconds: int | None = None
    view_count: int | None = None
    description: str = ""
    found_by: str = ""
    transcript_status: str = "not_checked"
    transcript_language: str = ""
    transcript_kind: str = ""
    transcript_file: str = ""
    markdown_file: str = ""
    transcript_chars: int = 0


def request_text(url: str, timeout: int = 45, tries: int = 3) -> str:
    last_error: Exception | None = None
    for attempt in range(1, tries + 1):
        try:
            req = Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept-Language": "en-US,en;q=0.9",
                },
            )
            with urlopen(req, timeout=timeout) as response:
                status = getattr(response, "status", response.getcode())
                if status and int(status) >= 400:
                    raise HTTPError(url, status, f"HTTP {status}", response.headers, response)
                raw = response.read()
                encoding = response.headers.get_content_charset() or "utf-8"
                return raw.decode(encoding, errors="replace")
        except (HTTPError, URLError, TimeoutError) as exc:
            last_error = exc
            if attempt < tries:
                time.sleep(1.5 * attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}") from last_error


def request_json(url: str, timeout: int = 45) -> Any:
    text = request_text(url, timeout=timeout)
    return json.loads(text)


def video_id_from_url_or_text(value: str) -> str | None:
    patterns = [
        r"(?:v=|/shorts/|/embed/)([A-Za-z0-9_-]{11})",
        r"youtu\.be/([A-Za-z0-9_-]{11})",
        r"^([A-Za-z0-9_-]{11})$",
    ]
    for pattern in patterns:
        match = re.search(pattern, value)
        if match:
            return match.group(1)
    return None


def youtube_watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def extract_balanced_json(text: str, marker: str) -> Any | None:
    start = text.find(marker)
    if start == -1:
        return None

    brace_start = text.find("{", start + len(marker))
    if brace_start == -1:
        return None

    depth = 0
    in_string = False
    escape = False
    for idx in range(brace_start, len(text)):
        char = text[idx]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[brace_start : idx + 1])
                except json.JSONDecodeError:
                    return None
    return None


def iter_dicts(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from iter_dicts(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_dicts(child)


def collect_search_results(query: str, limit: int) -> list[VideoResult]:
    search_url = "https://www.youtube.com/results?" + urlencode({"search_query": query})
    html = request_text(search_url)
    initial_data = extract_balanced_json(html, "ytInitialData")
    if initial_data is None:
        initial_data = extract_balanced_json(html, "var ytInitialData =")
    if initial_data is None:
        return []

    results: dict[str, VideoResult] = {}
    for item in iter_dicts(initial_data):
        renderer = item.get("videoRenderer")
        if not isinstance(renderer, dict):
            continue
        video_id = renderer.get("videoId")
        if not isinstance(video_id, str) or len(video_id) != 11:
            continue
        title = runs_text(renderer.get("title")) or renderer.get("title", {}).get("simpleText", "")
        channel = runs_text(renderer.get("ownerText")) or runs_text(renderer.get("shortBylineText"))

        results.setdefault(
            video_id,
            VideoResult(
                video_id=video_id,
                url=youtube_watch_url(video_id),
                title=clean_text(title),
                channel=clean_text(channel),
                found_by=f"youtube_search:{query}",
            ),
        )
        if len(results) >= limit:
            break

    return list(results.values())


def runs_text(value: Any) -> str:
    if isinstance(value, dict):
        if "simpleText" in value:
            return str(value["simpleText"])
        runs = value.get("runs")
        if isinstance(runs, list):
            return "".join(str(run.get("text", "")) for run in runs if isinstance(run, dict))
    return ""


def clean_text(text: str) -> str:
    text = unescape(text or "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def update_metadata_from_watch_page(video: VideoResult, player_response: dict[str, Any]) -> None:
    details = player_response.get("videoDetails") or {}
    microformat = (
        player_response.get("microformat", {}).get("playerMicroformatRenderer", {})
        if isinstance(player_response.get("microformat"), dict)
        else {}
    )

    video.title = clean_text(details.get("title") or microformat.get("title", {}).get("simpleText") or video.title)
    video.channel = clean_text(
        details.get("author")
        or microformat.get("ownerChannelName")
        or video.channel
    )
    video.publish_date = clean_text(microformat.get("publishDate") or video.publish_date)
    video.description = clean_text(details.get("shortDescription") or video.description)

    if details.get("lengthSeconds"):
        try:
            video.duration_seconds = int(details["lengthSeconds"])
        except ValueError:
            pass
    if details.get("viewCount"):
        try:
            video.view_count = int(details["viewCount"])
        except ValueError:
            pass


def get_player_response(video_id: str) -> dict[str, Any]:
    html = request_text(youtube_watch_url(video_id))
    player_response = extract_balanced_json(html, "var ytInitialPlayerResponse =")
    if player_response is None:
        player_response = extract_balanced_json(html, "ytInitialPlayerResponse")
    if not isinstance(player_response, dict):
        raise RuntimeError("Could not parse ytInitialPlayerResponse")
    return player_response


def caption_tracks(player_response: dict[str, Any]) -> list[dict[str, Any]]:
    captions = player_response.get("captions", {})
    renderer = captions.get("playerCaptionsTracklistRenderer", {}) if isinstance(captions, dict) else {}
    tracks = renderer.get("captionTracks", []) if isinstance(renderer, dict) else []
    return [track for track in tracks if isinstance(track, dict) and track.get("baseUrl")]


def choose_caption_track(tracks: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not tracks:
        return None

    def score(track: dict[str, Any]) -> tuple[int, int]:
        lang = str(track.get("languageCode", "")).lower()
        is_english = lang == "en" or lang.startswith("en-")
        is_auto = track.get("kind") == "asr"
        return (2 if is_english else 0, 1 if not is_auto else 0)

    return sorted(tracks, key=score, reverse=True)[0]


def set_query_param(url: str, key: str, value: str) -> str:
    split = urlsplit(url)
    params = dict(parse_qsl(split.query, keep_blank_values=True))
    params[key] = value
    return urlunsplit((split.scheme, split.netloc, split.path, urlencode(params), split.fragment))


def seconds_to_timestamp(seconds: float) -> str:
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def fetch_caption_text(track: dict[str, Any]) -> str:
    base_url = unescape(track["baseUrl"])
    json_url = set_query_param(base_url, "fmt", "json3")
    try:
        data = request_json(json_url)
        lines = []
        for event in data.get("events", []):
            if not isinstance(event, dict) or "segs" not in event:
                continue
            text = "".join(seg.get("utf8", "") for seg in event.get("segs", []) if isinstance(seg, dict))
            text = clean_text(text)
            if not text:
                continue
            timestamp = seconds_to_timestamp(float(event.get("tStartMs", 0)) / 1000)
            lines.append(f"[{timestamp}] {text}")
        if lines:
            return "\n".join(lines) + "\n"
    except Exception:
        pass

    vtt_url = set_query_param(base_url, "fmt", "vtt")
    vtt = request_text(vtt_url)
    return parse_vtt(vtt)


def fetch_transcript_via_api(video: VideoResult) -> str | None:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return None

    api = YouTubeTranscriptApi()
    transcript = api.fetch(video.video_id, languages=["en", "en-US", "en-GB"])
    video.transcript_language = getattr(transcript, "language_code", "") or "en"
    video.transcript_kind = "auto" if getattr(transcript, "is_generated", False) else "manual"

    lines = []
    for snippet in transcript:
        timestamp = seconds_to_timestamp(float(snippet.start))
        text = clean_text(snippet.text)
        if text:
            lines.append(f"[{timestamp}] {text}")
    return "\n".join(lines) + "\n" if lines else None


def parse_vtt(vtt: str) -> str:
    lines = []
    current_text: list[str] = []
    current_ts = ""

    def flush() -> None:
        nonlocal current_text, current_ts
        text = clean_text(" ".join(current_text))
        if text:
            lines.append(f"[{current_ts}] {text}" if current_ts else text)
        current_text = []
        current_ts = ""

    for raw_line in vtt.splitlines():
        line = raw_line.strip()
        if not line or line == "WEBVTT" or line.startswith("Kind:") or line.startswith("Language:"):
            continue
        if "-->" in line:
            flush()
            current_ts = line.split("-->", 1)[0].strip().split(".", 1)[0]
            continue
        if re.fullmatch(r"\d+", line):
            continue
        current_text.append(re.sub(r"<[^>]+>", "", line))
    flush()
    return "\n".join(lines) + "\n"


def safe_filename(text: str, max_len: int = 80) -> str:
    text = clean_text(text).lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = text.strip("_") or "video"
    return text[:max_len].strip("_")


def save_transcript(video: VideoResult, out_dir: Path, transcript: str) -> None:
    txt_dir = out_dir / "transcripts" / "txt"
    md_dir = out_dir / "transcripts" / "markdown"
    txt_dir.mkdir(parents=True, exist_ok=True)
    md_dir.mkdir(parents=True, exist_ok=True)

    date_part = (
        video.publish_date[:10]
        if re.match(r"^\d{4}-\d{2}-\d{2}", video.publish_date or "")
        else "unknown_date"
    )
    stem = f"{date_part}_{video.video_id}_{safe_filename(video.title)}"
    txt_path = txt_dir / f"{stem}.txt"
    md_path = md_dir / f"{stem}.md"

    txt_header = (
        f"Title: {video.title}\n"
        f"Channel: {video.channel}\n"
        f"Published: {video.publish_date}\n"
        f"URL: {video.url}\n"
        f"Caption language: {video.transcript_language}\n"
        f"Caption kind: {video.transcript_kind or 'manual'}\n\n"
    )
    txt_path.write_text(txt_header + transcript, encoding="utf-8")

    md_header = (
        f"# {video.title}\n\n"
        f"- Channel: {video.channel}\n"
        f"- Published: {video.publish_date}\n"
        f"- URL: {video.url}\n"
        f"- Caption language: {video.transcript_language}\n"
        f"- Caption kind: {video.transcript_kind or 'manual'}\n\n"
    )
    md_path.write_text(md_header + transcript, encoding="utf-8")

    video.transcript_file = txt_path.relative_to(out_dir).as_posix()
    video.markdown_file = md_path.relative_to(out_dir).as_posix()
    video.transcript_chars = len(transcript)


def load_existing_transcript(video: VideoResult, out_dir: Path) -> bool:
    txt_dir = out_dir / "transcripts" / "txt"
    md_dir = out_dir / "transcripts" / "markdown"
    if not txt_dir.exists():
        return False

    txt_matches = sorted(txt_dir.glob(f"*_{video.video_id}_*.txt"))
    if not txt_matches:
        return False

    txt_path = txt_matches[-1]
    md_matches = sorted(md_dir.glob(f"*_{video.video_id}_*.md")) if md_dir.exists() else []
    md_path = md_matches[-1] if md_matches else None

    video.transcript_status = "saved"
    video.transcript_file = txt_path.relative_to(out_dir).as_posix()
    video.markdown_file = md_path.relative_to(out_dir).as_posix() if md_path else ""
    try:
        video.transcript_chars = len(txt_path.read_text(encoding="utf-8"))
    except OSError:
        video.transcript_chars = 0
    return True


def write_metadata(out_dir: Path, videos: list[VideoResult]) -> None:
    metadata_dir = out_dir / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)

    csv_path = metadata_dir / "videos.csv"
    json_path = metadata_dir / "videos.json"
    fieldnames = list(asdict(videos[0]).keys()) if videos else list(VideoResult("", "").__dict__.keys())

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for video in videos:
            writer.writerow(asdict(video))

    json_path.write_text(
        json.dumps([asdict(video) for video in videos], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_combined(out_dir: Path, videos: list[VideoResult]) -> None:
    combined_dir = out_dir / "combined"
    combined_dir.mkdir(parents=True, exist_ok=True)
    combined_path = combined_dir / "all_available_transcripts.md"

    parts = [
        "# Jamie Dimon 2026 YouTube Captions",
        "",
        f"Generated at: {datetime.now(timezone.utc).isoformat()}",
        "",
    ]
    for video in videos:
        if not video.markdown_file:
            continue
        md_text = (out_dir / video.markdown_file).read_text(encoding="utf-8")
        parts.extend(["---", "", md_text.strip(), ""])
    combined_path.write_text("\n".join(parts), encoding="utf-8")


def write_readme(out_dir: Path, videos: list[VideoResult]) -> None:
    readme = out_dir / "README.md"
    transcript_count = sum(1 for video in videos if video.transcript_file)
    readme.write_text(
        "\n".join(
            [
                "# Jamie Dimon 2026 YouTube",
                "",
                f"Videos collected: {len(videos)}",
                f"Videos with public captions saved: {transcript_count}",
                "",
                "Folder layout:",
                "",
                "- `metadata/videos.csv` and `metadata/videos.json`: video metadata and transcript status",
                "- `transcripts/txt/`: available public captions as plain text",
                "- `transcripts/markdown/`: available public captions as Markdown",
                "- `combined/all_available_transcripts.md`: all available captions combined",
                "",
                "Notes:",
                "",
                "- This script does not download video/audio.",
                "- It uses `youtube-transcript-api` when installed, then falls back to caption tracks visible on the public watch page.",
                "- Some YouTube videos do not expose public transcripts/captions; those remain in metadata with a status.",
                "- Search results can change over time, so re-running may discover different videos.",
                "",
            ]
        ),
        encoding="utf-8",
    )


def dedupe_videos(videos: Iterable[VideoResult]) -> list[VideoResult]:
    result: dict[str, VideoResult] = {}
    for video in videos:
        if not video.video_id:
            continue
        if video.video_id not in result:
            result[video.video_id] = video
        elif not result[video.video_id].found_by and video.found_by:
            result[video.video_id].found_by = video.found_by
    return list(result.values())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Find 2026 Jamie Dimon YouTube videos and save public captions."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("dimon_2026_youtube"),
        help="Output folder. Default: dimon_2026_youtube",
    )
    parser.add_argument(
        "--no-search",
        action="store_true",
        help="Use only built-in seed videos; skip YouTube search.",
    )
    parser.add_argument(
        "--search-limit",
        type=int,
        default=8,
        help="Maximum videos to keep from each YouTube search query. Default: 8",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.25,
        help="Seconds to sleep between requests. Default: 0.25",
    )
    parser.add_argument(
        "--year",
        type=str,
        default="2026",
        help="Keep videos whose publish date starts with this year. Default: 2026",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    videos: list[VideoResult] = []
    for url in SEED_VIDEO_URLS:
        video_id = video_id_from_url_or_text(url)
        if video_id:
            videos.append(
                VideoResult(
                    video_id=video_id,
                    url=youtube_watch_url(video_id),
                    found_by="seed",
                )
            )

    if not args.no_search:
        for query in SEARCH_QUERIES:
            print(f"Searching YouTube: {query}")
            try:
                videos.extend(collect_search_results(query, limit=args.search_limit))
            except Exception as exc:
                print(f"  Search failed for {query!r}: {exc}", file=sys.stderr)
            time.sleep(args.sleep)

    videos = dedupe_videos(videos)
    print(f"Checking {len(videos)} candidate videos")

    checked: list[VideoResult] = []
    for video in videos:
        print(f"[{video.video_id}] Fetching metadata/captions")
        try:
            player_response = get_player_response(video.video_id)
            update_metadata_from_watch_page(video, player_response)

            if args.year and video.publish_date and not video.publish_date.startswith(args.year):
                video.transcript_status = f"skipped_publish_date:{video.publish_date}"
                checked.append(video)
                time.sleep(args.sleep)
                continue

            if load_existing_transcript(video, out_dir):
                checked.append(video)
                time.sleep(args.sleep)
                continue

            transcript = None
            try:
                transcript = fetch_transcript_via_api(video)
            except Exception as exc:
                video.transcript_status = f"youtube_transcript_api_failed: {exc}"

            if transcript:
                video.transcript_status = "saved"
                save_transcript(video, out_dir, transcript)
            else:
                tracks = caption_tracks(player_response)
                track = choose_caption_track(tracks)
                if track is None:
                    if video.transcript_status == "not_checked":
                        video.transcript_status = "no_public_caption_track"
                else:
                    video.transcript_language = str(track.get("languageCode", ""))
                    video.transcript_kind = str(track.get("kind", "manual"))
                    transcript = fetch_caption_text(track)
                    if transcript.strip():
                        video.transcript_status = "saved"
                        save_transcript(video, out_dir, transcript)
                    else:
                        video.transcript_status = "caption_track_empty"
        except Exception as exc:
            video.transcript_status = f"error: {exc}"
        checked.append(video)
        time.sleep(args.sleep)

    checked.sort(key=lambda item: (item.publish_date or "9999-99-99", item.title))
    write_metadata(out_dir, checked)
    write_combined(out_dir, checked)
    write_readme(out_dir, checked)

    saved = sum(1 for video in checked if video.transcript_status == "saved")
    print(f"Done. Videos: {len(checked)}; captions saved: {saved}; output: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
