"""Tests for Database, SongRepository, and PlaylistRepository."""

from __future__ import annotations

import os
import tempfile
import unittest

from skylight.db import Database, PlaylistRepository, SongRepository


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
        self.playlist_repo.add_song("music/A.mp3")
        self.assertEqual(
            self.playlist_repo.get_playlist_song_paths("Favorites"),
            ["music/A.mp3"],
        )

