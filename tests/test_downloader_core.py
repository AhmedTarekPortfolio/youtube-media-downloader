from pathlib import Path
import unittest

from downloader_core import (
    DownloadMode,
    DownloadPreferences,
    build_format_selector,
    human_bytes,
    parse_quality,
    validate_youtube_url,
)


class DownloaderCoreTests(unittest.TestCase):
    def test_accepts_video_and_playlist_urls(self):
        self.assertEqual(validate_youtube_url("youtu.be/abc123"), "https://youtu.be/abc123")
        url = "https://www.youtube.com/playlist?list=PL123"
        self.assertEqual(validate_youtube_url(url, require_playlist=True), url)

    def test_rejects_other_hosts_and_missing_playlist_id(self):
        with self.assertRaises(ValueError):
            validate_youtube_url("https://example.com/video")
        with self.assertRaises(ValueError):
            validate_youtube_url("https://youtube.com/watch?v=abc", require_playlist=True)

    def test_quality_parser(self):
        self.assertEqual(parse_quality("1080p"), 1080)
        self.assertIsNone(parse_quality("best"))
        with self.assertRaises(ValueError):
            parse_quality("cinema")

    def test_format_selector(self):
        self.assertEqual(build_format_selector(DownloadMode.AUDIO), "bestaudio/best")
        self.assertIn("height<=720", build_format_selector(DownloadMode.VIDEO, 720))
        with self.assertRaises(ValueError):
            build_format_selector(DownloadMode.VIDEO)

    def test_preferences_validate_fragment_count(self):
        with self.assertRaises(ValueError):
            DownloadPreferences(Path("downloads"), concurrent_fragments=0)

    def test_human_bytes(self):
        self.assertEqual(human_bytes(1024), "1.0 KB")
        self.assertEqual(human_bytes(None), "unknown")


if __name__ == "__main__":
    unittest.main()
