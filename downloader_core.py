"""Shared models and helpers for the video and playlist downloaders."""

from __future__ import annotations

import re
import shutil
import sys
import threading
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse


YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
}
QUALITY_CHOICES = (2160, 1440, 1080, 720, 480, 360, 240, 144)


class DownloadMode(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"
    BEST = "best"


@dataclass(frozen=True, slots=True)
class DownloadPreferences:
    output_directory: Path
    mode: DownloadMode = DownloadMode.BEST
    quality: int | None = None
    audio_format: str = "mp3"
    audio_quality: str = "192"
    subtitles: tuple[str, ...] = ()
    write_info_json: bool = False
    write_thumbnail: bool = False
    concurrent_fragments: int = 4
    ffmpeg_location: str | None = None
    simulate: bool = False

    def __post_init__(self) -> None:
        if self.mode is DownloadMode.VIDEO and self.quality is None:
            raise ValueError("Video mode requires a target quality.")
        if not 1 <= self.concurrent_fragments <= 16:
            raise ValueError("Concurrent fragments must be between 1 and 16.")


def validate_youtube_url(value: str, *, require_playlist: bool = False) -> str:
    """Validate and normalize a YouTube URL for safe CLI use."""

    value = value.strip()
    if not value:
        raise ValueError("A YouTube URL is required.")

    parsed = urlparse(value if "://" in value else f"https://{value}")
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in YOUTUBE_HOSTS:
        raise ValueError("Enter a valid youtube.com or youtu.be URL.")

    if require_playlist:
        playlist_id = parse_qs(parsed.query).get("list", [""])[0]
        if not playlist_id:
            raise ValueError("The URL does not contain a YouTube playlist ID.")

    return parsed.geturl()


def parse_quality(value: str | int | None) -> int | None:
    if value is None or str(value).lower() == "best":
        return None
    cleaned = re.sub(r"p$", "", str(value).strip().lower())
    try:
        quality = int(cleaned)
    except ValueError as exc:
        raise ValueError("Quality must be 'best' or a number such as 1080.") from exc
    if quality < 144 or quality > 4320:
        raise ValueError("Quality must be between 144p and 4320p.")
    return quality


def build_format_selector(mode: DownloadMode, quality: int | None = None) -> str:
    if mode is DownloadMode.AUDIO:
        return "bestaudio/best"
    if mode is DownloadMode.BEST:
        return "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/best"
    if quality is None:
        raise ValueError("A target quality is required for video mode.")
    return (
        f"bv*[height<={quality}][ext=mp4]+ba[ext=m4a]/"
        f"bv*[height<={quality}]+ba/"
        f"best[height<={quality}][ext=mp4]/"
        f"best[height<={quality}]/best"
    )


def media_size(info: dict[str, Any]) -> int | None:
    return info.get("filesize") or info.get("filesize_approx")


def human_bytes(value: int | float | None) -> str:
    if not value:
        return "unknown"
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return "unknown"


def ffmpeg_available(location: str | None = None) -> bool:
    if location:
        candidate = Path(location).expanduser()
        return candidate.exists() or shutil.which(str(candidate)) is not None
    return shutil.which("ffmpeg") is not None


class TerminalProgress:
    """Thread-safe single-line progress output for yt-dlp hooks."""

    def __init__(self, *, enabled: bool = True) -> None:
        self.enabled = enabled
        self._lock = threading.Lock()
        self.completed = 0

    def __call__(self, data: dict[str, Any]) -> None:
        if not self.enabled:
            return
        status = data.get("status")
        with self._lock:
            if status == "downloading":
                percent = str(data.get("_percent_str", "--")).strip()
                speed = str(data.get("_speed_str", "--")).strip()
                eta = str(data.get("_eta_str", "--")).strip()
                fragment = ""
                if data.get("fragment_index") and data.get("fragment_count"):
                    fragment = f" | Part {data['fragment_index']}/{data['fragment_count']}"
                print(
                    f"\r{percent:>7} | {speed:>12} | ETA {eta:>8}{fragment}",
                    end="",
                    flush=True,
                )
            elif status == "finished":
                self.completed += 1
                filename = Path(str(data.get("filename", "media"))).name
                print(f"\nDownloaded: {filename}\nProcessing media...", flush=True)
            elif status == "error":
                print("\nA download item failed.", file=sys.stderr, flush=True)


def common_ydl_options(
    preferences: DownloadPreferences,
    progress: TerminalProgress,
    *,
    playlist: bool,
) -> dict[str, Any]:
    base = preferences.output_directory.expanduser().resolve()
    base.mkdir(parents=True, exist_ok=True)
    filename = "%(title)s [%(id)s].%(ext)s"
    if playlist:
        filename = "%(playlist_title,playlist|Playlist)s/%(playlist_index)03d - " + filename

    options: dict[str, Any] = {
        "format": build_format_selector(preferences.mode, preferences.quality),
        "outtmpl": str(base / filename),
        "noplaylist": not playlist,
        "windowsfilenames": True,
        "continuedl": True,
        "overwrites": False,
        "retries": 10,
        "fragment_retries": 10,
        "file_access_retries": 3,
        "socket_timeout": 30,
        "concurrent_fragment_downloads": preferences.concurrent_fragments,
        "progress_hooks": [progress],
        "merge_output_format": "mp4",
        "simulate": preferences.simulate,
        "writeinfojson": preferences.write_info_json,
        "writethumbnail": preferences.write_thumbnail,
        "quiet": not progress.enabled,
        "no_warnings": False,
    }

    if preferences.ffmpeg_location:
        options["ffmpeg_location"] = preferences.ffmpeg_location

    if preferences.subtitles:
        options.update(
            {
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitleslangs": list(preferences.subtitles),
                "embedsubtitles": True,
            }
        )

    postprocessors: list[dict[str, Any]] = []
    if preferences.mode is DownloadMode.AUDIO:
        postprocessors.append(
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": preferences.audio_format,
                "preferredquality": preferences.audio_quality,
            }
        )
    if preferences.write_thumbnail:
        postprocessors.append({"key": "EmbedThumbnail"})
    if preferences.write_info_json:
        postprocessors.append({"key": "FFmpegMetadata", "add_metadata": True})
    if postprocessors:
        options["postprocessors"] = postprocessors

    return options


def rights_notice() -> str:
    return (
        "Download only content you own or are authorized to save. "
        "You are responsible for respecting copyright and platform terms."
    )
