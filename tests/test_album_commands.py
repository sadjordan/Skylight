"""Tests for album download authentication failure handling."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

from skylight.commands import CommandContext, build_default_registry
from skylight.config import AppConfig, PlayerState
from skylight.db import Database, PlaylistRepository, SongRepository
from skylight.services.album_service import (
    AlbumCandidate,
    AlbumTrack,
    ScoredYouTubeCandidate,
    serialize_album_tracks,
)
from skylight.services.downloader import YouTubeAuthenticationRequiredError


class AlbumCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_authentication_failure_pauses_remaining_album_tracks(self) -> None:
        album = AlbumCandidate(
            album_id="release-1",
            album_name="Florescence",
            artist_name="Maisie Peters",
            track_count=3,
            source="musicbrainz",
        )
        tracks = [
            AlbumTrack(index, "Maisie Peters", f"Track {index}")
            for index in range(1, 4)
        ]
        candidate = ScoredYouTubeCandidate(
            title="Maisie Peters - Track 1 Official Audio",
            link="https://www.youtube.com/watch?v=example",
            channel="Maisie Peters",
            duration_sec=180,
            score=90,
            tier="official_audio",
        )
        album_service = MagicMock()
        album_service.search_albums.return_value = [album]
        album_service.fetch_album_tracks.return_value = tracks
        album_service.rank_track_candidates.return_value = [candidate]
        downloader = MagicMock()
        downloader.download_album_track.side_effect = (
            YouTubeAuthenticationRequiredError("Sign in is required.")
        )
        ctx = CommandContext(
            config=MagicMock(),
            state=MagicMock(),
            db=MagicMock(),
            song_repo=MagicMock(),
            playlist_repo=MagicMock(),
            player=MagicMock(),
            downloader=downloader,
            lyrics_service=MagicMock(),
            registry=build_default_registry(),
            album_service=album_service,
        )
        ctx.song_repo.find_existing_song_by_artist_title.return_value = None

        output = io.StringIO()
        with (
            patch("builtins.input", side_effect=["yes", "yes"]),
            redirect_stdout(output),
        ):
            await ctx.registry.dispatch("query album Florescence by Maisie Peters", ctx)

        self.assertEqual(downloader.download_album_track.call_count, 1)
        self.assertIn("Album download paused", output.getvalue())
        self.assertIn("3. Track 3", output.getvalue())
        ctx.playlist_repo.create_album.assert_called_once_with(
            "Florescence",
            "Maisie Peters",
            [],
            album_download_error=True,
            album_tracks_json=serialize_album_tracks(tracks),
        )


class AlbumRetryCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.music_dir = os.path.join(self.temp_dir.name, "music")
        os.makedirs(self.music_dir)
        db_path = os.path.join(self.temp_dir.name, "albums.db")
        self.db = Database(db_path)
        self.db.initialize()
        self.song_repo = SongRepository(self.db, default_playlist="default")
        self.playlist_repo = PlaylistRepository(
            self.db, default_playlist="default"
        )
        self.playlist_repo.universal_playlist()
        self.song_repo.add_downloaded_song(
            os.path.join(self.music_dir, "Track One.mp3"),
            "https://youtube.example/one",
            artist_name="Maisie Peters",
            song_name="Track One",
        )
        self.playlist_repo.create_album(
            "Florescence",
            "Maisie Peters",
            ["1"],
            album_download_error=False,
        )

        self.album = AlbumCandidate(
            album_id="release-1",
            album_name="Florescence",
            artist_name="Maisie Peters",
            track_count=2,
            source="musicbrainz",
        )
        self.tracks = [
            AlbumTrack(1, "Maisie Peters", "Track One"),
            AlbumTrack(2, "Maisie Peters", "Track Two"),
        ]
        self.candidate = ScoredYouTubeCandidate(
            title="Maisie Peters - Track Two Official Audio",
            link="https://www.youtube.com/watch?v=track-two",
            channel="Maisie Peters",
            duration_sec=180,
            score=90,
            tier="official_audio",
        )
        self.album_service = MagicMock()
        self.album_service.search_albums.return_value = [self.album]
        self.album_service.fetch_album_tracks.return_value = self.tracks
        self.album_service.rank_track_candidates.return_value = [self.candidate]
        self.downloader = MagicMock()
        self.downloader.download_album_track.side_effect = RuntimeError(
            "temporary network error"
        )
        self.registry = build_default_registry()
        self.ctx = CommandContext(
            config=AppConfig(
                default_directory=self.music_dir,
                db_file=db_path,
            ),
            state=PlayerState(),
            db=self.db,
            song_repo=self.song_repo,
            playlist_repo=self.playlist_repo,
            player=MagicMock(),
            downloader=self.downloader,
            lyrics_service=MagicMock(),
            registry=self.registry,
            album_service=self.album_service,
        )

    async def asyncTearDown(self) -> None:
        self.temp_dir.cleanup()

    async def test_album_retry_updates_error_flag_as_tracks_succeed(self) -> None:
        await self.registry.dispatch("album retry Florescence", self.ctx)

        info = self.playlist_repo.get_playlist_info(
            "Florescence", playlist_type="album"
        )
        assert info is not None
        self.assertTrue(info.album_download_error)
        self.assertEqual(info.song_count, 1)
        self.downloader.download_album_track.assert_called_once()

        def finish_download(
            link: str, artist_name: str, song_name: str
        ) -> str:
            return self.song_repo.add_downloaded_song(
                os.path.join(self.music_dir, f"{song_name}.mp3"),
                link,
                artist_name=artist_name,
                song_name=song_name,
            )

        self.downloader.download_album_track.side_effect = finish_download
        await self.registry.dispatch("album retry Florescence", self.ctx)

        info = self.playlist_repo.get_playlist_info(
            "Florescence", playlist_type="album"
        )
        assert info is not None
        self.assertFalse(info.album_download_error)
        self.assertEqual(info.song_count, 2)
        self.album_service.search_albums.assert_called_with(
            "Florescence by Maisie Peters", limit=10
        )

    async def test_album_retry_rejects_complete_or_unknown_albums(self) -> None:
        self.song_repo.add_downloaded_song(
            os.path.join(self.music_dir, "Track Two.mp3"),
            "https://youtube.example/two",
            artist_name="Maisie Peters",
            song_name="Track Two",
        )
        output = io.StringIO()
        with redirect_stdout(output):
            await self.registry.dispatch("album retry Florescence", self.ctx)
            await self.registry.dispatch("album retry XQZ-Not-An-Album-999", self.ctx)

        self.assertIn("Album 'Florescence' is complete", output.getvalue())
        self.assertIn("No saved album found", output.getvalue())
        self.downloader.download_album_track.assert_not_called()
        info = self.playlist_repo.get_playlist_info(
            "Florescence", playlist_type="album"
        )
        assert info is not None
        self.assertEqual(info.song_count, 2)

    async def test_album_retry_uses_persisted_tracks_without_external_search(
        self,
    ) -> None:
        self.playlist_repo.create_album(
            "Florescence",
            "Maisie Peters",
            ["1"],
            album_download_error=True,
            album_tracks_json=serialize_album_tracks(self.tracks),
        )
        self.album_service.search_albums.reset_mock()

        def finish_download(
            link: str, artist_name: str, song_name: str
        ) -> str:
            return self.song_repo.add_downloaded_song(
                os.path.join(self.music_dir, f"{song_name}.mp3"),
                link,
                artist_name=artist_name,
                song_name=song_name,
            )

        self.downloader.download_album_track.side_effect = finish_download
        await self.registry.dispatch("album retry Florescence", self.ctx)

        self.album_service.search_albums.assert_not_called()
        info = self.playlist_repo.get_playlist_info(
            "Florescence", playlist_type="album"
        )
        assert info is not None
        self.assertFalse(info.album_download_error)
        self.assertEqual(info.song_count, 2)


if __name__ == "__main__":
    unittest.main()
