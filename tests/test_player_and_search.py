"""Tests for PlayerState, MusicPlayer queue helpers, and fuzzy search."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from skylight.audio.player import MusicPlayer
from skylight.config import AppConfig, PlayerState
from skylight.services.search import search_query, search_song, song_from_index


class PlayerAndSearchTests(unittest.TestCase):
    """Verify queue index math, playback state changes, and search safety."""

    def setUp(self) -> None:
        self.config = AppConfig()
        self.state = PlayerState(
            num_songs=3,
            count=0,
            song_dict={
                0: ("Alpha.mp3", "music/Alpha.mp3"),
                1: ("Beta.mp3", "music/Beta.mp3"),
                2: ("Gamma.mp3", "music/Gamma.mp3"),
            },
        )
        self.player = MusicPlayer(
            config=self.config,
            state=self.state,
            song_repo=MagicMock(),
            playlist_repo=MagicMock(),
        )

    def test_search_query_handles_empty_candidates(self) -> None:
        self.assertIsNone(search_query("Alpha", []))

    def test_search_song_finds_close_match(self) -> None:
        self.assertEqual(search_song("Beta", self.state), "Beta.mp3")

    def test_search_song_matches_metadata_artist_and_title(self) -> None:
        metadata_map = {
            "music/Gamma.mp3": ("Muse", "Starlight"),
        }
        self.assertEqual(
            search_song("Muse Starlight", self.state, metadata_map=metadata_map),
            "Gamma.mp3",
        )

    def test_song_from_index_name_and_index(self) -> None:
        self.assertEqual(
            song_from_index("2", self.state, output="name"), "Beta.mp3"
        )
        self.assertEqual(song_from_index("1", self.state, output="index"), 1)

    @patch("skylight.audio.player.pygame")
    def test_toggle_pause_and_repeat(self, mock_pygame: MagicMock) -> None:
        mock_music = mock_pygame.mixer.music
        self.player.toggle_pause()
        self.assertTrue(self.state.paused)
        mock_music.pause.assert_called_once()

        self.player.toggle_pause()
        self.assertFalse(self.state.paused)
        mock_music.unpause.assert_called_once()

        self.player.toggle_repeat()
        self.assertTrue(self.state.repeat)
        self.player.toggle_repeat()
        self.assertFalse(self.state.repeat)

    @patch("skylight.audio.player.pygame")
    def test_play_by_query_matches_title(self, mock_pygame: MagicMock) -> None:
        self.player.play_by_query("Gamma")
        self.assertEqual(self.state.count, 1)
        mock_pygame.mixer.music.stop.assert_called_once()
