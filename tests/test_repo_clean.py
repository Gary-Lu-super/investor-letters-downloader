"""Guard for a public repository: it must hold code and docs only.

Downloaded letters are copyrighted and credentials are secret, so neither may
ever be committed. These checks inspect what git tracks and fail loudly if
something that looks like downloaded content or a credential slipped in.
"""
from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# Formats the downloader produces, or that letters commonly come in.
CONTENT_SUFFIXES = {
    ".pdf", ".html", ".htm", ".txt", ".epub", ".doc", ".docx", ".rtf", ".odt",
    ".pptx", ".csv", ".vtt", ".srt", ".zip",
}
ALLOWED_TEXT_FILES = {"requirements.txt"}
CREDENTIAL_PATTERNS = ("client_secret*.json", "credentials*.json", "*token*.json", "*.pickle", ".env")
MAX_TRACKED_BYTES = 200_000  # the biggest source file is far smaller


def tracked_files() -> list[str]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True
        ).stdout.decode()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return [name for name in out.split("\0") if name]


def test_no_downloaded_content_is_tracked():
    offenders = [
        name for name in tracked_files()
        if Path(name).suffix.lower() in CONTENT_SUFFIXES and Path(name).name not in ALLOWED_TEXT_FILES
    ]
    assert offenders == [], f"letter-like files are tracked: {offenders}"


def test_data_folder_holds_only_the_placeholder():
    in_data = [name for name in tracked_files() if name.startswith("data/")]
    assert in_data == ["data/.gitkeep"]


def test_no_credentials_are_tracked():
    offenders = [
        name for name in tracked_files()
        if any(fnmatch.fnmatch(Path(name).name.lower(), pattern) for pattern in CREDENTIAL_PATTERNS)
    ]
    assert offenders == [], f"credential files are tracked: {offenders}"


def test_no_oversized_files_are_tracked():
    offenders = [
        name for name in tracked_files()
        if (REPO_ROOT / name).is_file() and (REPO_ROOT / name).stat().st_size > MAX_TRACKED_BYTES
    ]
    assert offenders == [], f"unexpectedly large tracked files: {offenders}"
