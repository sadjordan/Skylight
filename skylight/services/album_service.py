"""Keyless album metadata lookup and studio/lyric-video YouTube ranking."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

import requests
from rapidfuzz import fuzz

_NEGATIVE_KEYWORDS = (
    "live",
    "cover",
    "karaoke",
    "nightcore",
    "slowed",
    "reverb",
    "sped up",
    "8d",
    "instrumental",
    "reaction",
    "teaser",
    "remix",
    "acoustic",
    "shorts",
    "full album",
)
_VIDEO_NOISE_KEYWORDS = ("official video", "music video", "official mv")
_UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_ALBUM_BY_ARTIST_RE = re.compile(
    r"^\s*(?P<album>.+?)\s+by\s+(?P<artist>.+?)\s*$", re.IGNORECASE
)


def _normalized_text(value: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", value.casefold()).split())


def _escape_musicbrainz_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def sanitize_filename_component(value: str) -> str:
    """Clean a string so it is safe as part of a cross-platform filename."""
    cleaned = _UNSAFE_FILENAME_RE.sub(" ", value)
    return " ".join(cleaned.split()).strip()


def parse_duration_seconds(raw: Any) -> int | None:
    """Parse seconds from int/float or ``MM:SS`` / ``HH:MM:SS`` string."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        val = int(raw)
        return val if val > 0 else None
    if isinstance(raw, str):
        parts = raw.strip().split(":")
        if all(p.isdigit() for p in parts) and 1 <= len(parts) <= 3:
            total = 0
            for part in parts:
                total = total * 60 + int(part)
            return total if total > 0 else None
    return None


@dataclass(frozen=True)
class AlbumTrack:
    """Canonical track entry within an album."""

    track_number: int
    artist_name: str
    song_name: str
    duration_ms: int | None = None


@dataclass(frozen=True)
class AlbumCandidate:
    """Album search result from iTunes or MusicBrainz."""

    album_id: str
    album_name: str
    artist_name: str
    track_count: int | None
    source: str  # "itunes" | "musicbrainz"
    tracks: tuple[AlbumTrack, ...] = ()


@dataclass(frozen=True)
class ScoredYouTubeCandidate:
    """YouTube search candidate annotated with ranking score and tier."""

    title: str
    link: str
    channel: str
    duration_sec: int | None
    score: float
    tier: str


def score_youtube_candidate(
    candidate: dict[str, Any],
    artist_name: str,
    song_name: str,
    expected_duration_ms: int | None = None,
) -> ScoredYouTubeCandidate:
    """Score a YouTube candidate, favoring studio/publisher audio then lyric videos."""
    title = str(candidate.get("title") or "").strip()
    link = str(candidate.get("link") or "").strip()
    channel = str(
        candidate.get("channel")
        or candidate.get("uploader")
        or ""
    ).strip()
    duration_sec = parse_duration_seconds(candidate.get("duration"))

    title_l = title.lower()
    channel_l = channel.lower()
    artist_l = artist_name.strip().lower()
    song_l = song_name.strip().lower()

    score = 0.0
    tier = "fallback"

    # Publisher / Topic / Official Audio signals
    is_topic = channel_l.endswith("- topic") or channel_l.endswith("– topic")
    is_artist_channel = bool(artist_l and artist_l in channel_l)
    has_official_audio = "official audio" in title_l
    has_provided = "provided to youtube" in title_l
    has_official_lyric = "official lyric" in title_l
    has_lyric_video = "lyric video" in title_l or "lyrics" in title_l

    if is_topic or has_provided:
        score += 65.0
        tier = "publisher_topic"
    elif is_artist_channel and (has_official_audio or "audio" in title_l):
        score += 55.0
        tier = "official_audio"
    elif has_official_audio:
        score += 40.0
        tier = "official_audio"
    elif has_official_lyric:
        score += 38.0
        tier = "lyric_video"
    elif has_lyric_video:
        score += 30.0
        tier = "lyric_video"

    # Title and artist relevance
    if song_l and song_l in title_l:
        score += 20.0
    else:
        ratio = fuzz.partial_ratio(song_l, title_l) if song_l and title_l else 0
        if ratio >= 75:
            score += 12.0
        else:
            score -= 60.0

    if artist_l and (artist_l in title_l or artist_l in channel_l):
        score += 10.0

    # Penalize unwanted variants not in the canonical track name
    for kw in _NEGATIVE_KEYWORDS:
        if kw in title_l and kw not in song_l:
            score -= 100.0

    for mv_kw in _VIDEO_NOISE_KEYWORDS:
        if mv_kw in title_l and mv_kw not in song_l:
            score -= 25.0

    # Duration sanity check against canonical track runtime
    if expected_duration_ms and duration_sec:
        expected_sec = expected_duration_ms / 1000.0
        diff = abs(duration_sec - expected_sec)
        if diff <= 15:
            score += 25.0
        elif diff <= 30:
            score += 10.0
        elif diff > 60:
            score -= 80.0

    return ScoredYouTubeCandidate(
        title=title,
        link=link,
        channel=channel,
        duration_sec=duration_sec,
        score=score,
        tier=tier,
    )


class AlbumService:
    """Discovers albums and ranks per-track YouTube downloads."""

    ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
    ITUNES_LOOKUP_URL = "https://itunes.apple.com/lookup"
    MUSICBRAINZ_RELEASE_URL = "https://musicbrainz.org/ws/2/release"
    _MB_HEADERS = {
        "User-Agent": "SkylightMusicPlayer/0.4 (https://github.com/skylight)"
    }

    def __init__(self, request_timeout: float = 10.0) -> None:
        self.request_timeout = request_timeout

    def search_albums(
        self, query: str, limit: int = 10
    ) -> list[AlbumCandidate]:
        """Search both providers and rank results by album and artist relevance."""
        query_parts = _ALBUM_BY_ARTIST_RE.match(query)
        if query_parts:
            album_name = query_parts.group("album").strip()
            artist_name = query_parts.group("artist").strip()
            provider_query = f"{album_name} {artist_name}"
            musicbrainz_query = (
                f'release:"{_escape_musicbrainz_value(album_name)}" AND '
                f'artist:"{_escape_musicbrainz_value(artist_name)}"'
            )
        else:
            album_name = artist_name = ""
            provider_query = query.strip()
            musicbrainz_query = provider_query

        provider_limit = min(max(limit * 3, 25), 50)
        results = [
            *self._search_itunes(provider_query, limit=provider_limit),
            *self._search_musicbrainz(
                musicbrainz_query, limit=provider_limit
            ),
        ]

        ranked: list[tuple[float, int, AlbumCandidate]] = []
        seen: set[tuple[str, str]] = set()
        for order, candidate in enumerate(results):
            identity = (
                _normalized_text(candidate.album_name),
                _normalized_text(candidate.artist_name),
            )
            if identity in seen:
                continue
            seen.add(identity)
            score = self._score_album_candidate(
                query,
                candidate,
                album_name=album_name,
                artist_name=artist_name,
            )
            if score >= 35:
                ranked.append((score, order, candidate))

        ranked.sort(
            key=lambda item: (
                -item[0],
                -(item[2].track_count or 0),
                item[1],
            )
        )
        return [candidate for _score, _order, candidate in ranked[:limit]]

    @staticmethod
    def _score_album_candidate(
        query: str,
        candidate: AlbumCandidate,
        *,
        album_name: str = "",
        artist_name: str = "",
    ) -> float:
        """Score title and artist together so artist-only hits do not dominate."""
        if album_name and artist_name:
            title_score = fuzz.WRatio(album_name, candidate.album_name)
            artist_score = fuzz.WRatio(artist_name, candidate.artist_name)
            score = title_score * 0.65 + artist_score * 0.35
            if title_score < 50:
                score -= 30
            if artist_score < 50:
                score -= 20
            return score

        best_score = float(fuzz.WRatio(query, candidate.album_name))
        words = query.split()
        for split_at in range(1, len(words)):
            left = " ".join(words[:split_at])
            right = " ".join(words[split_at:])
            for title_query, artist_query in ((left, right), (right, left)):
                title_score = fuzz.WRatio(
                    title_query, candidate.album_name
                )
                artist_score = fuzz.WRatio(
                    artist_query, candidate.artist_name
                )
                split_score = title_score * 0.65 + artist_score * 0.35
                if title_score < 50:
                    split_score -= 30
                if artist_score < 50:
                    split_score -= 20
                best_score = max(best_score, split_score)
        return best_score

    def _search_itunes(
        self, query: str, limit: int = 10
    ) -> list[AlbumCandidate]:
        try:
            resp = requests.get(
                self.ITUNES_SEARCH_URL,
                params={"term": query, "entity": "album", "limit": limit},
                timeout=self.request_timeout,
            )
            resp.raise_for_status()
            items = resp.json().get("results") or []
        except (requests.RequestException, ValueError):
            return []

        albums: list[AlbumCandidate] = []
        for item in items:
            cid = item.get("collectionId")
            cname = str(item.get("collectionName") or "").strip()
            artist = str(item.get("artistName") or "").strip()
            if not cid or not cname:
                continue
            albums.append(
                AlbumCandidate(
                    album_id=str(cid),
                    album_name=cname,
                    artist_name=artist or "Unknown Artist",
                    track_count=item.get("trackCount"),
                    source="itunes",
                )
            )
        return albums

    def _search_musicbrainz(
        self, query: str, limit: int = 10
    ) -> list[AlbumCandidate]:
        try:
            resp = requests.get(
                self.MUSICBRAINZ_RELEASE_URL,
                params={"query": query, "fmt": "json", "limit": limit},
                headers=self._MB_HEADERS,
                timeout=self.request_timeout,
            )
            resp.raise_for_status()
            releases = resp.json().get("releases") or []
        except (requests.RequestException, ValueError):
            return []

        albums: list[AlbumCandidate] = []
        for rel in releases:
            rid = rel.get("id")
            title = str(rel.get("title") or "").strip()
            if not rid or not title:
                continue
            credits = rel.get("artist-credit") or []
            artist = "".join(
                str(c.get("name") or "") + str(c.get("joinphrase") or "")
                for c in credits
                if isinstance(c, dict)
            ).strip()
            albums.append(
                AlbumCandidate(
                    album_id=str(rid),
                    album_name=title,
                    artist_name=artist or "Unknown Artist",
                    track_count=rel.get("track-count"),
                    source="musicbrainz",
                )
            )
        return albums

    def fetch_album_tracks(self, album: AlbumCandidate) -> list[AlbumTrack]:
        """Fetch ordered tracklist ``1..N`` for ``album``."""
        if album.tracks:
            return list(album.tracks)
        if album.source == "itunes":
            return self._fetch_itunes_tracks(album)
        if album.source == "musicbrainz":
            return self._fetch_musicbrainz_tracks(album)
        return []

    def _fetch_itunes_tracks(self, album: AlbumCandidate) -> list[AlbumTrack]:
        try:
            resp = requests.get(
                self.ITUNES_LOOKUP_URL,
                params={"id": album.album_id, "entity": "song"},
                timeout=self.request_timeout,
            )
            resp.raise_for_status()
            items = resp.json().get("results") or []
        except (requests.RequestException, ValueError):
            return []

        raw_tracks = [
            item
            for item in items
            if item.get("wrapperType") == "track"
            and item.get("kind") == "song"
            and item.get("trackName")
        ]
        raw_tracks.sort(
            key=lambda item: (
                int(item.get("discNumber") or 1),
                int(item.get("trackNumber") or 0),
            )
        )
        tracks: list[AlbumTrack] = []
        for idx, item in enumerate(raw_tracks, start=1):
            tracks.append(
                AlbumTrack(
                    track_number=idx,
                    artist_name=str(
                        item.get("artistName") or album.artist_name
                    ).strip(),
                    song_name=str(item.get("trackName")).strip(),
                    duration_ms=item.get("trackTimeMillis"),
                )
            )
        return tracks

    def _fetch_musicbrainz_tracks(
        self, album: AlbumCandidate
    ) -> list[AlbumTrack]:
        try:
            resp = requests.get(
                f"{self.MUSICBRAINZ_RELEASE_URL}/{album.album_id}",
                params={"inc": "recordings+artists", "fmt": "json"},
                headers=self._MB_HEADERS,
                timeout=self.request_timeout,
            )
            resp.raise_for_status()
            media = resp.json().get("media") or []
        except (requests.RequestException, ValueError):
            return []

        tracks: list[AlbumTrack] = []
        seq = 1
        for disc in media:
            disc_tracks = sorted(
                disc.get("tracks") or [],
                key=lambda item: int(item.get("position") or 0),
            )
            for item in disc_tracks:
                title = str(item.get("title") or "").strip()
                if not title:
                    continue
                tracks.append(
                    AlbumTrack(
                        track_number=seq,
                        artist_name=album.artist_name,
                        song_name=title,
                        duration_ms=item.get("length"),
                    )
                )
                seq += 1
        return tracks

    def rank_track_candidates(
        self,
        track: AlbumTrack,
        search_fn: Callable[[str, int], dict],
        per_query_limit: int = 6,
    ) -> list[ScoredYouTubeCandidate]:
        """Query YouTube in tiers: studio/publisher audio -> lyric video -> fallback."""
        queries = [
            f"{track.artist_name} {track.song_name} official audio",
            f"{track.artist_name} {track.song_name} lyric video",
        ]
        by_link: dict[str, ScoredYouTubeCandidate] = {}

        def _collect(query: str) -> list[ScoredYouTubeCandidate]:
            try:
                res = search_fn(query, per_query_limit)
            except Exception:
                return []
            items = (res or {}).get("result") or []
            scored_batch: list[ScoredYouTubeCandidate] = []
            for item in items:
                scored = score_youtube_candidate(
                    item,
                    track.artist_name,
                    track.song_name,
                    expected_duration_ms=track.duration_ms,
                )
                if not scored.link:
                    continue
                scored_batch.append(scored)
                prev = by_link.get(scored.link)
                if prev is None or scored.score > prev.score:
                    by_link[scored.link] = scored
            return scored_batch

        tier1 = _collect(queries[0])
        has_strong_publisher = any(
            c.tier in ("publisher_topic", "official_audio") and c.score >= 55.0
            for c in tier1
        )
        if not has_strong_publisher:
            _collect(queries[1])

        if not by_link:
            _collect(f"{track.artist_name} {track.song_name}")

        return sorted(
            by_link.values(), key=lambda c: c.score, reverse=True
        )
