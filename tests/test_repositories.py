"""Tests for Database, SongRepository, and PlaylistRepository."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from skylight.commands import CommandContext, build_default_registry
from skylight.config import AppConfig, PlayerState
from skylight.db import (
    Database,
    LogRepository,
    PlaylistRepository,
    SongRepository,
)


class RepositoryTests(unittest.TestCase):
    """Exercise SQLite repositories against an isolated temporary database."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_songs.db")
        self.db = Database(self.db_path)
        self.db.initialize()
        self.song_repo = SongRepository(self.db, default_playlist="default")
        self.playlist_repo = PlaylistRepository(
            self.db, default_playlist="default"
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_universal_playlist_and_song_registration(self) -> None:
        self.playlist_repo.universal_playlist()
        self.assertEqual(self.playlist_repo.playlist_list(), ["default"])

        self.song_repo.add_downloaded_song(
            "music/Test Track.mp3", "https://example.com/watch?v=1"
        )
        song_id = self.song_repo.find_song_id_from_name("music/Test Track.mp3")
        self.assertEqual(song_id, "1")
        self.assertEqual(
            self.song_repo.find_download_link_from_pk(song_id),
            "https://example.com/watch?v=1",
        )
        self.assertEqual(
            self.playlist_repo.get_playlist_song_paths("default"),
            ["music/Test Track.mp3"],
        )

    def test_lyrics_and_metadata_roundtrip(self) -> None:
        self.playlist_repo.universal_playlist()
        self.song_repo.add_downloaded_song("music/Track.mp3", "https://yt/1")
        self.song_repo.update_artist_and_song(
            "music/Track.mp3", "Artist", "Track"
        )
        self.song_repo.update_lyrics("music/Track.mp3", "la la la")
        self.assertEqual(
            self.song_repo.get_lyrics("music/Track.mp3"), "la la la"
        )

    def test_playlist_create_select_and_add(self) -> None:
        self.playlist_repo.universal_playlist()
        self.song_repo.add_downloaded_song("music/A.mp3", "https://yt/a")
        self.playlist_repo.create_playlists("Favorites")
        self.assertIn("Favorites", self.playlist_repo.playlist_list())

        self.playlist_repo.select_playlist("Favorites")
        self.assertEqual(self.playlist_repo.selected_playlist, "Favorites")
        self.assertTrue(self.playlist_repo.add_song("music/A.mp3"))
        # Duplicate add to the same playlist should be blocked
        self.assertFalse(self.playlist_repo.add_song("music/A.mp3"))
        self.assertEqual(
            self.playlist_repo.get_playlist_song_paths("Favorites"),
            ["music/A.mp3"],
        )

    def test_sync_directory_and_first_song_removal(self) -> None:
        music_dir = Path(self.temp_dir.name) / "music"
        music_dir.mkdir()
        (music_dir / "First.mp3").write_bytes(b"1")
        (music_dir / "Second.mp3").write_bytes(b"2")

        self.playlist_repo.universal_playlist()
        added = self.song_repo.sync_directory(str(music_dir))
        self.assertEqual(added, 2)
        self.assertEqual(self.song_repo.sync_directory(str(music_dir)), 0)

        self.playlist_repo.select_playlist("default")
        self.assertTrue(self.playlist_repo.delete_song(str(music_dir / "First.mp3")))
        self.assertEqual(
            self.playlist_repo.get_playlist_song_paths("default"),
            [str(music_dir / "Second.mp3")],
        )

    def test_playlist_description_replace_and_append(self) -> None:
        self.playlist_repo.universal_playlist()
        self.playlist_repo.create_playlists("Chill")
        self.playlist_repo.select_playlist("Chill")

        with patch("builtins.input", side_effect=["Late night tracks", "yes"]):
            self.playlist_repo.add_playlist_description()
        self.assertEqual(
            self.playlist_repo.display_playlist_description(),
            "Late night tracks",
        )

        with patch("builtins.input", side_effect=["a", "Acoustic focus", "yes"]):
            self.playlist_repo.add_playlist_description()
        self.assertEqual(
            self.playlist_repo.display_playlist_description(),
            "Late night tracks\nAcoustic focus",
        )

    def test_metadata_counters_and_playlist_info(self) -> None:
        self.playlist_repo.universal_playlist()
        self.song_repo.add_downloaded_song(
            "music/Muse - Starlight.mp3",
            "https://yt/1",
            artist_name="Muse",
            song_name="Starlight",
        )
        self.song_repo.increment_listened(
            "music/Muse - Starlight.mp3", timestamp="2026-12-01 17:00:00"
        )
        self.song_repo.increment_skipped("music/Muse - Starlight.mp3")
        self.playlist_repo.record_playlist_switch(
            "default", timestamp="2026-12-01 17:05:00"
        )
        self.playlist_repo.increment_playlist_songs_listened("default")

        rec = self.song_repo.get_song_record("music/Muse - Starlight.mp3")
        assert rec is not None
        self.assertEqual(rec.times_listened, 1)
        self.assertEqual(rec.times_skipped, 1)
        self.assertEqual(rec.last_listened_to, "2026-12-01 17:00:00")

        info = self.playlist_repo.get_playlist_info("default")
        assert info is not None
        self.assertEqual(info.switched_to, 1)
        self.assertEqual(info.songs_listened, 1)
        self.assertEqual(info.last_accessed, "2026-12-01 17:05:00")
        self.assertEqual(info.song_count, 1)

    def test_listening_log_and_audit_log(self) -> None:
        log_repo = LogRepository(self.db)
        log_repo.log_listen(
            "music/Muse - Starlight.mp3", date_time="2026-12-01 18:00:00"
        )
        log_repo.log_action("play Starlight", date_time="2026-12-01 18:01:00")

        listening = log_repo.get_listening_logs()
        self.assertEqual(len(listening), 1)
        self.assertEqual(listening[0].song, "music/Muse - Starlight.mp3")
        self.assertEqual(listening[0].date_time, "2026-12-01 18:00:00")

        audit = log_repo.get_audit_logs()
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0].action, "play Starlight")
        self.assertEqual(audit[0].date_time, "2026-12-01 18:01:00")


class AuditDispatchTests(unittest.IsolatedAsyncioTestCase):
    """Verify CommandRegistry.dispatch writes entries to audit_log."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "audit_test.db")
        self.db = Database(self.db_path)
        self.db.initialize()
        self.log_repo = LogRepository(self.db)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    async def test_dispatch_logs_non_empty_commands_and_ignores_blank(
        self,
    ) -> None:
        from unittest.mock import MagicMock

        registry = build_default_registry()
        ctx = CommandContext(
            config=AppConfig(db_file=self.db_path),
            state=PlayerState(),
            db=self.db,
            song_repo=SongRepository(self.db),
            playlist_repo=PlaylistRepository(self.db),
            player=MagicMock(),
            downloader=MagicMock(),
            lyrics_service=MagicMock(),
            registry=registry,
            log_repo=self.log_repo,
        )

        await registry.dispatch("", ctx)
        await registry.dispatch("   ", ctx)
        await registry.dispatch(" ", ctx)
        await registry.dispatch("now", ctx)
        await registry.dispatch("unknowncmd", ctx)

        entries = self.log_repo.get_audit_logs()
        self.assertEqual([e.action for e in entries], ["unknowncmd", "now", " "])

