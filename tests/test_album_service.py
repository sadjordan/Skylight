"""Tests for album discovery and provider-result ranking."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from skylight.services.album_service import AlbumCandidate, AlbumService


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
        ):
            results = self.service.search_albums("Florescence Maisie Peters")

        self.assertEqual(results[0], candidates[2])

    def test_queries_both_sources_with_structured_artist_query(self) -> None:
        with (
            patch.object(self.service, "_search_itunes", return_value=[]) as itunes,
            patch.object(
                self.service, "_search_musicbrainz", return_value=[]
            ) as musicbrainz,
        ):
            self.service.search_albums("Florescence by Maisie Peters", limit=10)

        itunes.assert_called_once_with("Florescence Maisie Peters", limit=30)
        musicbrainz.assert_called_once_with(
            'release:"Florescence" AND artist:"Maisie Peters"', limit=30
        )


if __name__ == "__main__":
    unittest.main()
