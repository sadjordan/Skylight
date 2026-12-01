"""Unit tests for keyless lyrics providers, fallback chain, worker, and reset."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from skylight.commands import CommandContext, build_default_registry
from skylight.config import AppConfig, PlayerState
from skylight.db import Database, PlaylistRepository, SongRepository
from skylight.services.lyrics import (
    LyricsService,
    parse_artist_title_from_filename,
)
from skylight.services.lyrics_worker import LyricsWorker


def _mock_response(status_code: int, payload: object = None, text: str = "") -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    if payload is not None:
        resp.json.return_value = payload
    else:
        resp.json.side_effect = ValueError("No JSON")
    return resp


class LyricsServiceTests(unittest.IsolatedAsyncioTestCase):
    """Test keyless lyrics providers, fallback order, reset flow, and worker."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "lyrics_test.db")
        self.db = Database(self.db_path)
        self.db.initialize()
        self.song_repo = SongRepository(self.db, default_playlist="default")
        self.playlist_repo = PlaylistRepository(
            self.db, default_playlist="default"
        )
        self.playlist_repo.universal_playlist()
        self.config = AppConfig(db_file=self.db_path)
        self.service = LyricsService(self.config, self.song_repo)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_parse_artist_title_from_filename_strips_noise(self) -> None:
        self.assertEqual(
            parse_artist_title_from_filename(
                "Muse - Starlight [Official Music Video].mp3"
            ),
            ("Muse", "Starlight"),
        )
        self.assertEqual(
            parse_artist_title_from_filename(
                "Coldplay - Yellow (Lyrics) (HD).mp3"
            ),
            ("Coldplay", "Yellow"),
        )
        self.assertIsNone(parse_artist_title_from_filename("JustATitle.mp3"))

    @patch("skylight.services.lyrics.requests.get")
    def test_lrclib_primary_succeeds_without_hitting_ovh(
        self, mock_get: MagicMock
    ) -> None:
        mock_get.return_value = _mock_response(
            200, {"plainLyrics": "Hold you in my arms"}
        )
        lyrics, provider = self.service.fetch_lyrics_with_fallback(
            "Muse", "Starlight"
        )
        self.assertEqual(lyrics, "Hold you in my arms")
        self.assertEqual(provider, "lrclib")
        self.assertEqual(mock_get.call_count, 1)

    @patch("skylight.services.lyrics.requests.get")
    def test_lrclib_miss_falls_back_to_lyrics_ovh(
        self, mock_get: MagicMock
    ) -> None:
        mock_get.side_effect = [
            _mock_response(404, {}),
            _mock_response(200, []),
            _mock_response(200, {"lyrics": "Fallback lyrics text"}),
        ]
        lyrics, provider = self.service.fetch_lyrics_with_fallback(
            "Muse", "Starlight"
        )
        self.assertEqual(lyrics, "Fallback lyrics text")
        self.assertEqual(provider, "lyrics.ovh")
        self.assertEqual(mock_get.call_count, 3)

    @patch("skylight.services.lyrics.requests.get")
    def test_auto_extract_marks_error_when_all_providers_fail(
        self, mock_get: MagicMock
    ) -> None:
        self.song_repo.add_downloaded_song(
            "music/Muse - Unknown.mp3", "https://yt/u"
        )
        mock_get.side_effect = [
            _mock_response(404, {}),
            _mock_response(200, []),
            _mock_response(404, {}),
        ]
        ok = self.service.auto_extract_lyrics_for_song(
            "music/Muse - Unknown.mp3"
        )
        self.assertFalse(ok)
        rec = self.song_repo.get_song_record("music/Muse - Unknown.mp3")
        self.assertIsNotNone(rec)
        assert rec is not None
        self.assertEqual(rec.error, 1)
        self.assertIsNone(rec.lyrics)

    @patch("skylight.services.lyrics.requests.get")
    def test_duckduckgo_fallback_extracts_title_and_saves_lyrics(
        self, mock_get: MagicMock
    ) -> None:
        self.song_repo.add_downloaded_song(
            "music/StarlightNoDash.mp3", "https://yt/s"
        )
        ddg_html = (
            '<a class="result__a">Muse - Starlight Lyrics | Genius Lyrics</a>'
        )
        mock_get.side_effect = [
            _mock_response(200, text=ddg_html),
            _mock_response(200, {"plainLyrics": "Far away"}),
        ]
        ok = self.service.auto_extract_lyrics_for_song(
            "music/StarlightNoDash.mp3"
        )
        self.assertTrue(ok)
        rec = self.song_repo.get_song_record("music/StarlightNoDash.mp3")
        assert rec is not None
        self.assertEqual(rec.artist_name, "Muse")
        self.assertEqual(rec.song_name, "Starlight")
        self.assertEqual(rec.lyrics, "Far away")
        self.assertEqual(rec.error, 0)

    @patch("skylight.services.lyrics.requests.get")
    async def test_lyrics_worker_prioritizes_current_song(
        self, mock_get: MagicMock
    ) -> None:
        self.song_repo.add_downloaded_song(
            "music/Artist A - First.mp3", "https://yt/1"
        )
        self.song_repo.add_downloaded_song(
            "music/Artist B - Current.mp3", "https://yt/2"
        )
        state = PlayerState(
            num_songs=2,
            count=1,
            song_dict={
                0: ("Artist A - First.mp3", "music/Artist A - First.mp3"),
                1: ("Artist B - Current.mp3", "music/Artist B - Current.mp3"),
            },
        )
        mock_get.return_value = _mock_response(
            200, {"plainLyrics": "Current song lyrics"}
        )
        worker = LyricsWorker(state, self.song_repo, self.service)
        processed = await worker.run_once()
        self.assertEqual(processed, "music/Artist B - Current.mp3")
        self.assertEqual(
            self.song_repo.get_lyrics("music/Artist B - Current.mp3"),
            "Current song lyrics",
        )

    @patch("skylight.services.lyrics.requests.get")
    async def test_lyrics_reset_option_and_manual_entry(
        self, mock_get: MagicMock
    ) -> None:
        self.song_repo.add_downloaded_song(
            "music/Muse - Starlight.mp3", "https://yt/m"
        )
        registry = build_default_registry()
        state = PlayerState(
            num_songs=1,
            count=0,
            song_dict={0: ("Muse - Starlight.mp3", "music/Muse - Starlight.mp3")},
        )
        ctx = CommandContext(
            config=self.config,
            state=state,
            db=self.db,
            song_repo=self.song_repo,
            playlist_repo=self.playlist_repo,
            player=MagicMock(),
            downloader=MagicMock(),
            lyrics_service=self.service,
            registry=registry,
        )

        # Case 1: User selects candidate #1 and confirms save
        ddg_html = (
            '<a class="result__a">Muse - Starlight Lyrics | Genius Lyrics</a>'
            '<a class="result__a">Other - Song Lyrics - Genius</a>'
        )
        mock_get.side_effect = [
            _mock_response(200, text=ddg_html),
            _mock_response(200, []),
            _mock_response(200, {"plainLyrics": "Verified lyrics"}),
        ]
        with patch("builtins.input", side_effect=["1", "yes"]):
            await registry.dispatch("lyrics reset", ctx)

        rec = self.song_repo.get_song_record("music/Muse - Starlight.mp3")
        assert rec is not None
        self.assertEqual(rec.lyrics, "Verified lyrics")
        self.assertEqual(rec.artist_name, "Muse")
        self.assertEqual(rec.song_name, "Starlight")

        # Case 2: User picks manual ('m') and rejects confirmation ('no') -> unchanged
        mock_get.side_effect = [
            _mock_response(200, text=""),
            _mock_response(200, []),
            _mock_response(200, {"plainLyrics": "Wrong lyrics"}),
        ]
        with patch(
            "builtins.input",
            side_effect=["m", "Wrong Artist", "Wrong Song", "no"],
        ):
            await registry.dispatch("lyrics reset", ctx)

        rec_after = self.song_repo.get_song_record("music/Muse - Starlight.mp3")
        assert rec_after is not None
        self.assertEqual(rec_after.lyrics, "Verified lyrics")

