"""Fuzzy search and queue-index resolution helpers."""

from __future__ import annotations

from typing import Mapping, Sequence

from rapidfuzz import process

from skylight.config import PlayerState


def search_query(
    query: str, search_within: Sequence[str], threshold: int = 60
) -> str | None:
    """Return the best fuzzy match above ``threshold``, or ``None``."""
    if not search_within:
        return None
    result = process.extractOne(query, search_within)
    if result is None:
        return None
    match, score, _idx = result
    if score > threshold:
        return match
    return None


def search_song(
    query: str,
    state: PlayerState,
    threshold: int = 60,
    metadata_map: Mapping[str, tuple[str | None, str | None]] | None = None,
) -> str | None:
    """Fuzzy-search the active playlist (or queue) by filename and metadata."""
    source_dict = (
        state.playlist_songs if state.playlist_songs else state.song_dict
    )
    source_count = (
        state.playlist_num_songs if state.playlist_songs else state.num_songs
    )
    if source_count == 0:
        return None

    candidate_to_filename: dict[str, str] = {}
    candidates: list[str] = []

    for i in range(source_count):
        filename, filepath = source_dict[i]
        candidates.append(filename)
        candidate_to_filename[filename] = filename

        if metadata_map and filepath in metadata_map:
            artist, title = metadata_map[filepath]
            label_parts = [p.strip() for p in (artist, title) if p and p.strip()]
            if label_parts:
                meta_label = " - ".join(label_parts)
                if meta_label not in candidate_to_filename:
                    candidates.append(meta_label)
                    candidate_to_filename[meta_label] = filename

    matched = search_query(query, candidates, threshold=threshold)
    if matched is None:
        return None
    return candidate_to_filename[matched]


def song_from_index(
    song_query: int | str, state: PlayerState, output: str = "name"
) -> str | int | None:
    """Resolve a 1-based relative queue offset to a song name or queue index."""
    if state.num_songs == 0:
        return None
    if output == "name":
        index = (int(song_query) - 1 + state.count) % state.num_songs
        return state.song_dict[index][0]
    if output == "index":
        return (int(song_query) + state.count) % state.num_songs
    print("Unknown output function used")
    return None
