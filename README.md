# YouTube Media Downloader

Two polished Python command-line applications for downloading a single YouTube video or selected items from a playlist. The project uses `yt-dlp`, supports interactive and command-line workflows, and keeps shared validation and download configuration in one tested module.

> **Responsible use:** Download only content you own or are authorized to save. You are responsible for respecting copyright, creator rights, and YouTube's terms. This learning project is not a commercial downloading service.

## Features

- Single-video and playlist downloaders
- Best-quality or maximum-height video selection
- MP3, M4A, Opus, WAV, and FLAC audio extraction
- Subtitle download and embedding
- Thumbnail and metadata embedding
- Format inspection before downloading
- Playlist item listing, ranges, reverse order, and resume archive
- Retry, timeout, fragment, filename, and error-handling settings
- Custom terminal progress output
- Simulation mode for checking a command without writing media
- Clear exit codes and keyboard cancellation
- Unit-tested URL, quality, format, and configuration logic

## Requirements

- Python 3.10 or newer
- `yt-dlp`
- FFmpeg for high-quality video merging, audio conversion, subtitles, metadata, or thumbnails

Install Python dependencies:

```bash
python -m pip install -r requirements.txt
```

Install FFmpeg separately and ensure `ffmpeg` is available on `PATH`, or pass `--ffmpeg-location`.

## Single video examples

Interactive mode:

```bash
python youtube_downloader.py
```

Download the best available video:

```bash
python youtube_downloader.py "VIDEO_URL"
```

Download video up to 1080p with English and Arabic subtitles:

```bash
python youtube_downloader.py "VIDEO_URL" --quality 1080p --subtitles "en.*,ar.*"
```

Extract 320 kbps MP3 audio and embed the thumbnail:

```bash
python youtube_downloader.py "VIDEO_URL" --audio --audio-quality 320 --thumbnail
```

Inspect available formats:

```bash
python youtube_downloader.py "VIDEO_URL" --list-formats
```

## Playlist examples

Interactive mode:

```bash
python youtube_playlist_downloader.py
```

Download playlist items 5 through 12 up to 720p:

```bash
python youtube_playlist_downloader.py "PLAYLIST_URL" --quality 720 --start 5 --end 12 --yes
```

Download selected items as MP3:

```bash
python youtube_playlist_downloader.py "PLAYLIST_URL" --audio --items "1,3,7-10" --yes
```

List playlist items without downloading:

```bash
python youtube_playlist_downloader.py "PLAYLIST_URL" --list-only
```

## Tests

Run from the repository root:

```bash
python -m unittest discover -s tests -v
```

## Project structure

```text
youtube-media-downloader/
├── downloader_core.py
├── youtube_downloader.py
├── youtube_playlist_downloader.py
├── requirements.txt
├── tests/
│   └── test_downloader_core.py
└── README.md
```

## Notes

- The playlist downloader stores completed video IDs in `.download-archive.txt` so interrupted runs can resume without downloading the same items again.
- Actual media files and archives are ignored by Git and should never be committed.
- YouTube and yt-dlp behavior can change. Keep `yt-dlp` updated with `python -m pip install --upgrade yt-dlp`.
