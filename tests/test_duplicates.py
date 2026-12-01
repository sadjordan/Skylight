"""Unit tests for duplicate detection and download duplicate guards."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from skylight.config import AppConfig
from skylight.db import Database, PlaylistRepository, SongRepository
from skylight.services.downloader import YouTubeDownloader
from skylight.services.duplicates import (
    DuplicateDetector,
    extract_youtube_video_id,
    normalize_song_title,
)


class DuplicateDetectionTests(unittest.TestCase):
    """Test YouTube ID matching, file hashing, and near-title duplicate scans."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.music_dir = Path(self.temp_dir.name) / "music"
        self.music_dir.mkdir()
        self.db_path = os.path.join(self.temp_dir.name, "dup_test.db")
        self.db = Database(self.db_path)
        self.db.initialize()
        self.song_repo = SongRepository(self.db, default_playlist="default")
        self.playlist_repo = PlaylistRepository(
            self.db, default_playlist="default"
        )
        self.playlist_repo.universal_playlist()
        self.detector = DuplicateDetector(self.song_repo)
        self.config = AppConfig(
            default_directory=str(self.music_dir), db_file=self.db_path
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_extract_youtube_video_id_variants(self) -> None:
        self.assertEqual(
            extract_youtube_video_id("https://www.youtube.com/watch?v=abc123"),
            "abc123",
        )
        self.assertEqual(
            extract_youtube_video_id("https://youtu.be/abc123?t=10"),
            "abc123",
        )
        self.assertEqual(
            extract_youtube_video_id("https://youtube.com/shorts/xyz789"),
            "xyz789",
        )

    def test_normalize_song_title(self) -> None:
        self.assertEqual(
            normalize_song_title("Muse - Starlight [Official Music Video].mp3"),
            "muse starlight",
        )

    def test_check_download_duplicate_detects_same_video_id_and_title(self) -> None:
        self.song_repo.add_downloaded_song(
            f"{self.music_dir}/Muse - Starlight.mp3",
            "https://www.youtube.com/watch?v=Pgum6OT_VH8",
        )
        url_matches, title_matches = self.detector.check_download_duplicate(
            "https://youtu.be/Pgum6OT_VH8", "Different Video Title"
        )
        self.assertEqual(len(url_matches), 1)
        self.assertEqual(title_matches, [])

        url_m2, title_m2 = self.detector.check_download_duplicate(
            "https://www.youtube.com/watch?v=other",
            "Muse - Starlight (Official Audio)",
        )
        self.assertEqual(url_m2, [])
        self.assertEqual(len(title_m2), 1)

    def test_scan_library_finds_exact_and_near_duplicates(self) -> None:
        (self.music_dir / "Track One.mp3").write_bytes(b"identical-audio-bytes")
        (self.music_dir / "Track One Copy.mp3").write_bytes(
            b"identical-audio-bytes"
        )
        (self.music_dir / "Muse - Starlight [Official Music Video].mp3").write_bytes(
            b"audio-a"
        )
        (self.music_dir / "Muse - Starlight (Lyrics).mp3").write_bytes(b"audio-b")

        report = self.detector.scan_library(str(self.music_dir))
        self.assertEqual(len(report.exact_groups), 1)
        self.assertEqual(len(report.exact_groups[0]), 2)
        self.assertTrue(
            any(
                "Starlight" in a and "Starlight" in b
                for a, b, _score in report.near_title_pairs
            )
        )

    @patch("skylight.services.downloader.yt_dlp.YoutubeDL")
    def test_downloader_cancels_when_user_rejects_duplicate(
        self, mock_ydl: MagicMock
    ) -> None:
        self.song_repo.add_downloaded_song(
            f"{self.music_dir}/Muse - Starlight.mp3",
            "https://www.youtube.com/watch?v=Pgum6OT_VH8",
        )
        downloader = YouTubeDownloader(
            self.config, self.song_repo, duplicate_detector=self.detector
        )
        with patch("builtins.input", return_value="no"):
            downloaded = downloader.download_audio_and_register(
                "https://youtu.be/Pgum6OT_VH8", "Muse - Starlight"
            )
        self.assertFalse(downloaded)
        mock_ydl.assert_not_called()

