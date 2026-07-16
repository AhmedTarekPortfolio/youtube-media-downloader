"""Advanced command-line downloader for YouTube playlists."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence

import yt_dlp

from downloader_core import (
    DownloadMode,
    DownloadPreferences,
    TerminalProgress,
    common_ydl_options,
    ffmpeg_available,
    parse_quality,
    rights_notice,
    validate_youtube_url,
)


DEFAULT_OUTPUT = Path("YouTube Downloads")


def inspect_playlist(url: str) -> dict[str, Any]:
    options = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "ignoreerrors": True,
    }
    with yt_dlp.YoutubeDL(options) as downloader:
        info = downloader.extract_info(url, download=False)
    if not info:
        raise yt_dlp.utils.DownloadError("No playlist information was returned.")
    return info


def playlist_entries(info: dict[str, Any]) -> list[dict[str, Any]]:
    return [entry for entry in info.get("entries", []) if entry]


def print_playlist(info: dict[str, Any], *, show_entries: bool) -> None:
    entries = playlist_entries(info)
    print(f"\nPlaylist: {info.get('title') or 'Unknown playlist'}")
    print(f"Channel:  {info.get('channel') or info.get('uploader') or 'Unknown channel'}")
    print(f"Videos:   {len(entries)} available")
    if show_entries:
        print()
        for index, entry in enumerate(entries, start=1):
            duration = entry.get("duration")
            duration_text = f"{duration // 60}:{duration % 60:02d}" if isinstance(duration, int) else "--:--"
            print(f"{index:03d}. [{duration_text}] {entry.get('title') or 'Unavailable item'}")


def choose_mode() -> tuple[DownloadMode, int | None]:
    menu = {
        "1": (DownloadMode.BEST, None),
        "2": (DownloadMode.VIDEO, 1080),
        "3": (DownloadMode.VIDEO, 720),
        "4": (DownloadMode.VIDEO, 480),
        "5": (DownloadMode.VIDEO, 360),
        "6": (DownloadMode.AUDIO, None),
    }
    print("\n1. Best available\n2. Up to 1080p\n3. Up to 720p\n4. Up to 480p\n5. Up to 360p\n6. Audio only\n0. Cancel")
    while True:
        choice = input("Choice: ").strip()
        if choice == "0":
            raise KeyboardInterrupt
        if choice in menu:
            return menu[choice]
        print("Enter a number from 0 to 6.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", help="YouTube playlist URL; prompted when omitted")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quality", metavar="HEIGHT", help="Best video up to HEIGHT, e.g. 1080p")
    mode.add_argument("--audio", action="store_true", help="Extract audio only")
    parser.add_argument("--audio-format", choices=("mp3", "m4a", "opus", "wav", "flac"), default="mp3")
    parser.add_argument("--audio-quality", choices=("0", "5", "9", "128", "192", "256", "320"), default="192")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT, help="Download directory")
    parser.add_argument("--start", type=int, help="First playlist position to download")
    parser.add_argument("--end", type=int, help="Last playlist position to download")
    parser.add_argument("--items", help="Specific items/ranges, e.g. 1,3,7-10")
    parser.add_argument("--reverse", action="store_true", help="Download in reverse playlist order")
    parser.add_argument("--subtitles", metavar="LANGS", help="Comma-separated subtitle languages")
    parser.add_argument("--write-info-json", action="store_true", help="Save metadata JSON for each item")
    parser.add_argument("--thumbnail", action="store_true", help="Save and embed thumbnails")
    parser.add_argument("--fragments", type=int, default=4, help="Concurrent fragments, 1-16")
    parser.add_argument("--ffmpeg-location", help="Path to FFmpeg when it is not on PATH")
    parser.add_argument("--no-archive", action="store_true", help="Allow previously downloaded items to run again")
    parser.add_argument("--stop-on-error", action="store_true", help="Stop instead of continuing after an unavailable item")
    parser.add_argument("--list-only", action="store_true", help="List playlist items without downloading")
    parser.add_argument("--yes", action="store_true", help="Skip the confirmation prompt")
    parser.add_argument("--simulate", action="store_true", help="Resolve downloads without writing files")
    parser.add_argument("--quiet", action="store_true", help="Hide the custom progress line")
    return parser


def run(args: argparse.Namespace) -> int:
    url = validate_youtube_url(args.url or input("YouTube playlist URL: "), require_playlist=True)
    info = inspect_playlist(url)
    print_playlist(info, show_entries=args.list_only)
    if args.list_only:
        return 0
    if args.start is not None and args.start < 1:
        raise ValueError("--start must be at least 1.")
    if args.end is not None and args.end < 1:
        raise ValueError("--end must be at least 1.")
    if args.start and args.end and args.end < args.start:
        raise ValueError("--end cannot be smaller than --start.")

    if args.audio:
        mode, quality = DownloadMode.AUDIO, None
    elif args.quality:
        quality = parse_quality(args.quality)
        mode = DownloadMode.BEST if quality is None else DownloadMode.VIDEO
    elif args.url:
        mode, quality = DownloadMode.BEST, None
    else:
        mode, quality = choose_mode()

    if not args.yes:
        response = input("\nContinue with this playlist? [y/N]: ").strip().lower()
        if response not in {"y", "yes"}:
            print("Cancelled.")
            return 0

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
    options = common_ydl_options(preferences, progress, playlist=True)
    options.update(
        {
            "ignoreerrors": not args.stop_on_error,
            "playlistreverse": args.reverse,
        }
    )
    if args.start:
        options["playliststart"] = args.start
    if args.end:
        options["playlistend"] = args.end
    if args.items:
        options["playlist_items"] = args.items
    if not args.no_archive:
        options["download_archive"] = str(preferences.output_directory.expanduser().resolve() / ".download-archive.txt")

    print("\nStarting playlist download..." if not args.simulate else "\nSimulating playlist download...")
    with yt_dlp.YoutubeDL(options) as downloader:
        error_code = downloader.download([url])
    print(f"\nFinished. Completed items this run: {progress.completed}")
    print(f"Output: {preferences.output_directory.expanduser().resolve()}")
    return int(error_code or 0)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    print("YouTube Playlist Downloader\n" + rights_notice())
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
