"""Tests for album discovery, fallbacks, and provider-result ranking."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from skylight.services.album_service import (
    AlbumCandidate,
    AlbumService,
    AlbumTrack,
)


class AlbumSearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = AlbumService()

    def test_explicit_album_by_artist_ranks_exact_match_first(self) -> None:
        unrelated_artist = AlbumCandidate(
            album_id="welder",
            album_name="Florescence",
            artist_name="Welder",
            track_count=11,
            source="itunes",
        )
        artist_only_match = AlbumCandidate(
            album_id="session",
            album_name="Apple Music Home Session: Maisie Peters",
            artist_name="Maisie Peters",
            track_count=3,
            source="itunes",
        )
        exact_match = AlbumCandidate(
            album_id="maisie",
            album_name="Florescence",
            artist_name="Maisie Peters",
            track_count=11,
            source="musicbrainz",
        )
        with (
            patch.object(
                self.service,
                "_search_itunes",
                return_value=[artist_only_match, unrelated_artist],
            ),
            patch.object(
                self.service,
                "_search_musicbrainz",
                return_value=[unrelated_artist, exact_match],
            ),
            patch.object(self.service, "_search_deezer", return_value=[]),
            patch.object(
                self.service, "_search_youtube_playlists", return_value=[]
            ),
        ):
            results = self.service.search_albums(
                "Florescence by Maisie Peters"
            )

        self.assertEqual(results[0], exact_match)
        self.assertEqual(
            [(item.album_name, item.artist_name) for item in results],
            [
                ("Florescence", "Maisie Peters"),
                ("Florescence", "Welder"),
            ],
        )

    def test_unseparated_album_and_artist_are_ranked_by_both_parts(self) -> None:
        candidates = [
            AlbumCandidate(
                album_id="session",
                album_name="Apple Music Home Session: Maisie Peters",
                artist_name="Maisie Peters",
                track_count=3,
                source="musicbrainz",
            ),
            AlbumCandidate(
                album_id="welder",
                album_name="Florescence",
                artist_name="Welder",
                track_count=11,
                source="musicbrainz",
            ),
            AlbumCandidate(
                album_id="maisie",
                album_name="Florescence",
                artist_name="Maisie Peters",
                track_count=11,
                source="musicbrainz",
            ),
        ]
        with (
            patch.object(self.service, "_search_itunes", return_value=[]),
            patch.object(
                self.service, "_search_musicbrainz", return_value=candidates
            ),
            patch.object(self.service, "_search_deezer", return_value=[]),
            patch.object(
                self.service, "_search_youtube_playlists", return_value=[]
            ),
        ):
            results = self.service.search_albums("Florescence Maisie Peters")

        self.assertEqual(results[0], candidates[2])

    def test_queries_providers_and_falls_back_when_pass1_empty(self) -> None:
        with (
            patch.object(self.service, "_search_itunes", return_value=[]) as itunes,
            patch.object(
                self.service, "_search_musicbrainz", return_value=[]
            ) as musicbrainz,
            patch.object(
                self.service, "_search_deezer", return_value=[]
            ) as deezer,
            patch.object(
                self.service, "_search_youtube_playlists", return_value=[]
            ) as yt_pl,
        ):
            self.service.search_albums("Florescence by Maisie Peters", limit=10)

        itunes.assert_any_call("Florescence Maisie Peters", limit=30)
        itunes.assert_any_call("Florescence", limit=30)
        musicbrainz.assert_any_call(
            'release:"Florescence" AND artist:"Maisie Peters"', limit=30
        )
        deezer.assert_any_call("Florescence Maisie Peters", limit=30)
        yt_pl.assert_called_once_with("Florescence Maisie Peters", limit=5)

    def test_typo_in_artist_name_finds_album_via_pass2_fallback(self) -> None:
        exact_album = AlbumCandidate(
            album_id="dz-1",
            album_name="Florescence",
            artist_name="Maisie Peters",
            track_count=15,
            source="deezer",
        )

        def fake_deezer(query: str, limit: int = 10) -> list[AlbumCandidate]:
            if query == "florescence":
                return [exact_album]
            return []

        with (
            patch.object(self.service, "_search_itunes", return_value=[]),
            patch.object(self.service, "_search_musicbrainz", return_value=[]),
            patch.object(self.service, "_search_deezer", side_effect=fake_deezer),
            patch.object(
                self.service, "_search_youtube_playlists", return_value=[]
            ),
        ):
            results = self.service.search_albums(
                "florescence by maisie peteres"
            )

        self.assertEqual(results, [exact_album])

    @patch("skylight.services.album_service.requests.get")
    def test_deezer_search_and_tracklist_fetch(
        self, mock_get: MagicMock
    ) -> None:
        search_resp = MagicMock()
        search_resp.json.return_value = {
            "data": [
                {
                    "id": 999,
                    "title": "Florescence",
                    "artist": {"name": "Maisie Peters"},
                    "nb_tracks": 2,
                }
            ]
        }
        tracks_resp = MagicMock()
        tracks_resp.json.return_value = {
            "data": [
                {
                    "title": "Mary Janes",
                    "artist": {"name": "Maisie Peters"},
                    "duration": 195,
                },
                {
                    "title": "Audrey Hepburn",
                    "artist": {"name": "Maisie Peters"},
                    "duration": 210,
                },
            ]
        }
        mock_get.side_effect = [search_resp, tracks_resp]

        albums = self.service._search_deezer("Florescence", limit=5)
        self.assertEqual(len(albums), 1)
        self.assertEqual(albums[0].source, "deezer")

        tracks = self.service.fetch_album_tracks(albums[0])
        self.assertEqual(
            tracks,
            [
                AlbumTrack(1, "Maisie Peters", "Mary Janes", 195000),
                AlbumTrack(2, "Maisie Peters", "Audrey Hepburn", 210000),
            ],
        )

    @patch("skylight.services.album_service.yt_dlp.YoutubeDL")
    def test_youtube_playlist_fallback_extracts_ordered_tracks(
        self, mock_ydl_cls: MagicMock
    ) -> None:
        ydl = MagicMock()
        ydl.extract_info.return_value = {
            "entries": [
                {"title": "Maisie Peters - Mary Janes", "duration": 190},
                {"title": "Audrey Hepburn", "duration": 205},
            ]
        }
        mock_ydl_cls.return_value.__enter__.return_value = ydl

        yt_album = AlbumCandidate(
            album_id="https://www.youtube.com/playlist?list=PL123",
            album_name="Florescence",
            artist_name="Maisie Peters",
            track_count=2,
            source="youtube_playlist",
        )
        tracks = self.service.fetch_album_tracks(yt_album)
        self.assertEqual(
            tracks,
            [
                AlbumTrack(1, "Maisie Peters", "Mary Janes", 190000),
                AlbumTrack(2, "Maisie Peters", "Audrey Hepburn", 205000),
            ],
        )


if __name__ == "__main__":
    unittest.main()
