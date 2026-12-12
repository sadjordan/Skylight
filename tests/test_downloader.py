"""Unit tests for YouTube search fallback, yt-dlp client retries, and query safety."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

from yt_dlp.utils import DownloadError

from skylight.commands import CommandContext, build_default_registry
from skylight.config import AppConfig, PlayerState
from skylight.db import Database, PlaylistRepository, SongRepository
from skylight.services.downloader import (
    YouTubeAuthenticationRequiredError,
    YouTubeDownloader,
    build_js_runtimes,
)


class DownloaderResilienceTests(unittest.IsolatedAsyncioTestCase):
    """Verify JS runtime detection, search fallback, client retry, and error handling."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.music_dir = Path(self.temp_dir.name) / "music"
        self.music_dir.mkdir()
        self.db_path = os.path.join(self.temp_dir.name, "dl_test.db")
        self.db = Database(self.db_path)
        self.db.initialize()
        self.song_repo = SongRepository(self.db, default_playlist="default")
        self.playlist_repo = PlaylistRepository(
            self.db, default_playlist="default"
        )
        self.playlist_repo.universal_playlist()
        self.config = AppConfig(
            default_directory=str(self.music_dir), db_file=self.db_path
        )
        self.downloader = YouTubeDownloader(self.config, self.song_repo)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    @patch("skylight.services.downloader.shutil.which")
    def test_build_js_runtimes_detects_node(self, mock_which: MagicMock) -> None:
        mock_which.side_effect = lambda name: (
            "/opt/homebrew/bin/node" if name == "node" else None
        )
        runtimes = build_js_runtimes()
        self.assertEqual(runtimes, {"node": {"path": "/opt/homebrew/bin/node"}})

    @patch("skylight.services.downloader.yt_dlp.YoutubeDL")
    @patch(
        "skylight.services.downloader.VideosSearch",
        side_effect=TypeError("proxies unexpected"),
    )
    def test_search_videos_falls_back_to_ytdlp_on_videossearch_error(
        self, _mock_vs: MagicMock, mock_ydl_cls: MagicMock
    ) -> None:
        ydl_instance = MagicMock()
        ydl_instance.extract_info.return_value = {
            "entries": [
                {
                    "title": "Olivia Rodrigo - purple",
                    "url": "nXIXeFgBAa8",
                }
            ]
        }
        mock_ydl_cls.return_value.__enter__.return_value = ydl_instance

        res = self.downloader.search_videos("purple by olivia rodrigo", limit=5)
        self.assertEqual(len(res["result"]), 1)
        self.assertEqual(res["result"][0]["title"], "Olivia Rodrigo - purple")
        self.assertEqual(
            res["result"][0]["link"],
            "https://www.youtube.com/watch?v=nXIXeFgBAa8",
        )

    @patch("skylight.services.downloader.yt_dlp.YoutubeDL")
    @patch("skylight.services.downloader.time.sleep")
    def test_download_retries_transient_error_before_fallback(
        self, _mock_sleep: MagicMock, mock_ydl_cls: MagicMock
    ) -> None:
        first_ydl = MagicMock()
        first_ydl.extract_info.side_effect = DownloadError(
            "ERROR: [youtube] nXIXeFgBAa8: The page needs to be reloaded."
        )
        second_ydl = MagicMock()
        second_ydl.extract_info.return_value = {
            "title": "Olivia Rodrigo - purple (Lyric Video)",
            "artist": "Olivia Rodrigo",
            "track": "purple",
        }
        second_ydl.prepare_filename.return_value = (
            f"{self.music_dir}/Olivia Rodrigo - purple [Sanitized].webm"
        )

        mock_ydl_cls.return_value.__enter__.side_effect = [
            first_ydl,
            second_ydl,
        ]

        ok = self.downloader.download_audio_and_register(
            "https://www.youtube.com/watch?v=nXIXeFgBAa8",
            "Olivia Rodrigo - purple (Lyric Video)",
        )
        self.assertTrue(ok)
        rec = self.song_repo.get_song_record(
            f"{self.music_dir}/Olivia Rodrigo - purple [Sanitized].mp3"
        )
        self.assertIsNotNone(rec)
        assert rec is not None
        self.assertEqual(rec.artist_name, "Olivia Rodrigo")
        self.assertEqual(rec.song_name, "purple")

    @patch("skylight.services.downloader.time.sleep")
    @patch("skylight.services.downloader.yt_dlp.YoutubeDL")
    def test_transient_download_retries_are_bounded(
        self, mock_ydl_cls: MagicMock, mock_sleep: MagicMock
    ) -> None:
        ydl_instance = MagicMock()
        ydl_instance.extract_info.side_effect = DownloadError(
            "The page needs to be reloaded."
        )
        mock_ydl_cls.return_value.__enter__.return_value = ydl_instance
        self.downloader._CLIENT_STRATEGIES = (None,)

        with self.assertRaisesRegex(RuntimeError, "All YouTube download"):
            self.downloader.download_album_track(
                "https://www.youtube.com/watch?v=nXIXeFgBAa8",
                "Olivia Rodrigo",
                "purple",
            )

        self.assertEqual(ydl_instance.extract_info.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

    @patch("skylight.services.downloader.yt_dlp.YoutubeDL")
    def test_authentication_error_explains_browser_cookie_command(
        self, mock_ydl_cls: MagicMock
    ) -> None:
        ydl_instance = MagicMock()
        ydl_instance.extract_info.side_effect = DownloadError(
            "Sign in to confirm you’re not a bot."
        )
        mock_ydl_cls.return_value.__enter__.return_value = ydl_instance

        with self.assertRaises(YouTubeAuthenticationRequiredError) as raised:
            self.downloader.download_album_track(
                "https://www.youtube.com/watch?v=nXIXeFgBAa8",
                "Olivia Rodrigo",
                "purple",
            )

        self.assertIn("youtube auth <browser>", str(raised.exception))
        self.assertEqual(mock_ydl_cls.call_count, 3)

    @patch("skylight.services.downloader.yt_dlp.YoutubeDL")
    def test_fallback_clients_continue_after_an_authentication_error(
        self, mock_ydl_cls: MagicMock
    ) -> None:
        first_ydl = MagicMock()
        first_ydl.extract_info.side_effect = DownloadError(
            "Sign in to confirm you’re not a bot."
        )
        second_ydl = MagicMock()
        second_ydl.extract_info.return_value = {"title": "purple"}
        second_ydl.prepare_filename.return_value = (
            f"{self.music_dir}/purple.webm"
        )
        mock_ydl_cls.return_value.__enter__.side_effect = [
            first_ydl,
            second_ydl,
        ]

        self.downloader.download_album_track(
            "https://www.youtube.com/watch?v=nXIXeFgBAa8",
            "Olivia Rodrigo",
            "purple",
        )

        self.assertEqual(mock_ydl_cls.call_count, 2)

    @patch("skylight.services.downloader.yt_dlp.YoutubeDL")
    def test_configured_browser_cookies_are_passed_to_ytdlp(
        self, mock_ydl_cls: MagicMock
    ) -> None:
        self.downloader.set_browser_cookies("firefox")
        ydl_instance = MagicMock()
        ydl_instance.extract_info.return_value = {"title": "purple"}
        ydl_instance.prepare_filename.return_value = (
            f"{self.music_dir}/purple.webm"
        )
        mock_ydl_cls.return_value.__enter__.return_value = ydl_instance

        self.downloader.download_album_track(
            "https://www.youtube.com/watch?v=nXIXeFgBAa8",
            "Olivia Rodrigo",
            "purple",
        )

        options = mock_ydl_cls.call_args.args[0]
        self.assertEqual(options["cookiesfrombrowser"], ("firefox",))
        self.assertEqual(options["remote_components"], ["ejs:github"])
        self.assertEqual(
            options["format"], "bestaudio[ext!=mhtml]/bestaudio/best"
        )

    def test_cookie_session_skips_android_clients(self) -> None:
        self.assertIn(
            ["android_vr", "android"],
            self.downloader._active_client_strategies(),
        )
        self.downloader.set_browser_cookies("safari")
        strategies = self.downloader._active_client_strategies()
        self.assertNotIn(["android_vr", "android"], strategies)
        self.assertIn(["web_safari", "tv"], strategies)

    @patch("skylight.services.downloader.yt_dlp.YoutubeDL")
    def test_format_failure_mentions_yt_dlp_default_hint(
        self, mock_ydl_cls: MagicMock
    ) -> None:
        ydl_instance = MagicMock()
        ydl_instance.extract_info.side_effect = DownloadError(
            "ERROR: Requested format is not available."
        )
        mock_ydl_cls.return_value.__enter__.return_value = ydl_instance

        with self.assertRaisesRegex(RuntimeError, r'yt-dlp\[default\]'):
            self.downloader.download_album_track(
                "https://www.youtube.com/watch?v=raqxI6SBx7c",
                "Olivia Rodrigo",
                "drop dead",
            )

    async def test_youtube_auth_command_configures_session_browser(
        self,
    ) -> None:
        registry = build_default_registry()
        ctx = CommandContext(
            config=self.config,
            state=PlayerState(),
            db=self.db,
            song_repo=self.song_repo,
            playlist_repo=self.playlist_repo,
            player=MagicMock(),
            downloader=self.downloader,
            lyrics_service=MagicMock(),
            registry=registry,
        )

        await registry.dispatch("youtube auth firefox", ctx)

        self.assertEqual(self.downloader.cookies_from_browser, "firefox")

    async def test_cmd_query_catches_download_error_without_crashing(self) -> None:
        registry = build_default_registry()
        mock_downloader = MagicMock()
        mock_downloader.search_videos.return_value = {
            "result": [
                {
                    "title": "Olivia Rodrigo - purple (Lyric Video)",
                    "link": "https://www.youtube.com/watch?v=nXIXeFgBAa8",
                }
            ]
        }
        mock_downloader.download_audio_and_register.side_effect = RuntimeError(
            "All YouTube download strategies failed"
        )
        ctx = CommandContext(
            config=self.config,
            state=PlayerState(),
            db=self.db,
            song_repo=self.song_repo,
            playlist_repo=self.playlist_repo,
            player=MagicMock(),
            downloader=mock_downloader,
            lyrics_service=MagicMock(),
            registry=registry,
        )

        buf = io.StringIO()
        with patch("builtins.input", return_value="y"), redirect_stdout(buf):
            await registry.dispatch("query purple by olivia rodrigo", ctx)

        self.assertIn("Error downloading:", buf.getvalue())

