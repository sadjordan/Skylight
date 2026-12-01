"""Fuzzy search and queue-index resolution helpers."""

from __future__ import annotations

from typing import Sequence

from rapidfuzz import process

from skylight.config import PlayerState


def search_query(
    query: str, search_within: Sequence[str], threshold: int = 60
) -> str | None:
    """Return the best fuzzy match above ``threshold``, or ``None``."""
    result = process.extractOne(query, search_within)
    if result is None:
        return None
    match, score, _idx = result
    if score > threshold:
        return match
    return None


def search_song(
    query: str, state: PlayerState, threshold: int = 60
) -> str | None:
    """Fuzzy-search the currently loaded queue by song filename."""
    song_names = [state.song_dict[i][0] for i in range(state.num_songs)]
    return search_query(query, song_names, threshold=threshold)


def song_from_index(
    song_query: int | str, state: PlayerState, output: str = "name"
) -> str | int | None:
    """Resolve a 1-based relative queue offset to a song name or queue index."""
    if output == "name":
        index = (int(song_query) - 1 + state.count) % state.num_songs
        return state.song_dict[index][0]
    if output == "index":
        return (int(song_query) + state.count) % state.num_songs
    print("Unknown output function used")
    return None

