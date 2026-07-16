"""Advanced command-line downloader for a single YouTube video."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import yt_dlp

from downloader_core import (
    DownloadMode,
    DownloadPreferences,
    QUALITY_CHOICES,
    TerminalProgress,
    common_ydl_options,
    ffmpeg_available,
    human_bytes,
    media_size,
    parse_quality,
    rights_notice,
    validate_youtube_url,
)


DEFAULT_OUTPUT = Path("YouTube Downloads")


@dataclass(frozen=True, slots=True)
class VideoSummary:
    title: str
    channel: str
    duration_seconds: int | None
    qualities: tuple[int, ...]
    webpage_url: str

    @property
    def duration_text(self) -> str:
        if self.duration_seconds is None:
            return "unknown"
        minutes, seconds = divmod(self.duration_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:d}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:d}:{seconds:02d}"


def inspect_video(url: str) -> tuple[dict[str, Any], VideoSummary]:
    options = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True}
    with yt_dlp.YoutubeDL(options) as downloader:
        info = downloader.extract_info(url, download=False)
    if not info:
        raise yt_dlp.utils.DownloadError("No video information was returned.")
    qualities = sorted(
        {
            int(item["height"])
            for item in info.get("formats", [])
            if item.get("height") and item.get("vcodec") not in {None, "none"}
        },
        reverse=True,
    )
    summary = VideoSummary(
        title=info.get("title") or "Unknown title",
        channel=info.get("channel") or info.get("uploader") or "Unknown channel",
        duration_seconds=info.get("duration"),
        qualities=tuple(qualities),
        webpage_url=info.get("webpage_url") or url,
    )
    return info, summary


def print_summary(summary: VideoSummary) -> None:
    print(f"\nTitle:    {summary.title}")
    print(f"Channel:  {summary.channel}")
    print(f"Duration: {summary.duration_text}")
    print("Quality:  " + (", ".join(f"{q}p" for q in summary.qualities) or "audio only"))


def print_formats(info: dict[str, Any]) -> None:
    rows = []
    for item in info.get("formats", []):
        if not item.get("format_id"):
            continue
        resolution = f"{item.get('height')}p" if item.get("height") else "audio"
        codecs = f"{item.get('vcodec', '?')} / {item.get('acodec', '?')}"
        rows.append((str(item["format_id"]), resolution, str(item.get("ext", "?")), codecs, human_bytes(media_size(item))))
    print("\nID       RESOLUTION  EXT   CODECS                         SIZE")
    print("-" * 76)
    for format_id, resolution, extension, codecs, size in rows:
        print(f"{format_id:<8} {resolution:<11} {extension:<5} {codecs[:29]:<30} {size}")


def choose_interactively(qualities: Sequence[int]) -> tuple[DownloadMode, int | None]:
    shown = [q for q in QUALITY_CHOICES if q in qualities]
    print("\nChoose a download option:")
    print("1. Best available video")
    for index, quality in enumerate(shown, start=2):
        print(f"{index}. Video up to {quality}p")
    audio_index = len(shown) + 2
    print(f"{audio_index}. Audio only (MP3)")
    print("0. Cancel")
    while True:
        value = input("Choice: ").strip()
        if value == "0":
            raise KeyboardInterrupt
        if value == "1":
            return DownloadMode.BEST, None
        if value.isdigit() and 2 <= int(value) < audio_index:
            return DownloadMode.VIDEO, shown[int(value) - 2]
        if value == str(audio_index):
            return DownloadMode.AUDIO, None
        print("Enter one of the displayed numbers.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", help="YouTube video URL; prompted when omitted")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quality", metavar="HEIGHT", help="Best video up to HEIGHT, e.g. 1080p")
    mode.add_argument("--audio", action="store_true", help="Extract audio only")
    parser.add_argument("--audio-format", choices=("mp3", "m4a", "opus", "wav", "flac"), default="mp3")
    parser.add_argument("--audio-quality", choices=("0", "5", "9", "128", "192", "256", "320"), default="192")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT, help="Download directory")
    parser.add_argument("--subtitles", metavar="LANGS", help="Comma-separated subtitle languages, e.g. en.*,ar.*")
    parser.add_argument("--write-info-json", action="store_true", help="Save media metadata as JSON")
    parser.add_argument("--thumbnail", action="store_true", help="Save and embed the thumbnail")
    parser.add_argument("--fragments", type=int, default=4, help="Concurrent fragments, 1-16")
    parser.add_argument("--ffmpeg-location", help="Path to FFmpeg when it is not on PATH")
    parser.add_argument("--list-formats", action="store_true", help="Inspect formats without downloading")
    parser.add_argument("--simulate", action="store_true", help="Resolve the download without writing files")
    parser.add_argument("--quiet", action="store_true", help="Hide the custom progress line")
    return parser


def run(args: argparse.Namespace) -> int:
    url = validate_youtube_url(args.url or input("YouTube video URL: "))
    info, summary = inspect_video(url)
    print_summary(summary)
    if args.list_formats:
        print_formats(info)
        return 0

    if args.audio:
        mode, quality = DownloadMode.AUDIO, None
    elif args.quality:
        quality = parse_quality(args.quality)
        mode = DownloadMode.BEST if quality is None else DownloadMode.VIDEO
    elif args.url:
        mode, quality = DownloadMode.BEST, None
    else:
        mode, quality = choose_interactively(summary.qualities)

    preferences = DownloadPreferences(
        output_directory=args.output,
        mode=mode,
        quality=quality,
        audio_format=args.audio_format,
        audio_quality=args.audio_quality,
        subtitles=tuple(filter(None, (args.subtitles or "").split(","))),
        write_info_json=args.write_info_json,
        write_thumbnail=args.thumbnail,
        concurrent_fragments=args.fragments,
        ffmpeg_location=args.ffmpeg_location,
        simulate=args.simulate,
    )
    if (mode is DownloadMode.AUDIO or mode is DownloadMode.BEST or args.thumbnail or args.subtitles) and not ffmpeg_available(args.ffmpeg_location):
        print("Warning: FFmpeg was not found; merging, conversion, or embedding may fail.", file=sys.stderr)

    progress = TerminalProgress(enabled=not args.quiet)
    options = common_ydl_options(preferences, progress, playlist=False)
    print("\nStarting download..." if not args.simulate else "\nSimulating download...")
    with yt_dlp.YoutubeDL(options) as downloader:
        error_code = downloader.download([url])
    if error_code:
        return int(error_code)
    print(f"\nCompleted. Output: {preferences.output_directory.expanduser().resolve()}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    print("YouTube Video Downloader\n" + rights_notice())
    try:
        return run(args)
    except ValueError as error:
        parser.error(str(error))
    except yt_dlp.utils.DownloadError as error:
        print(f"Download error: {error}", file=sys.stderr)
        print("Try updating yt-dlp: python -m pip install --upgrade yt-dlp", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nCancelled.")
        return 130
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
