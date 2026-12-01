"""Keyless lyrics retrieval, metadata candidate lookup, and DB caching."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from skylight.cli_helpers import prompt_yes_no
from skylight.config import AppConfig
from skylight.db.song_repository import SongRepository

_BRACKET_NOISE_RE = re.compile(
    r"[\(\[][^\)\]]*(?:official|video|audio|lyric|lyrics|visualizer|hd|4k|mv|remaster|live|explicit|clean)[^\)\]]*[\)\]]",
    re.IGNORECASE,
)


def parse_artist_title_from_filename(filename: str) -> tuple[str, str] | None:
    """Heuristically extract ``(artist, song_name)`` from a song filename."""
    stem = Path(filename).name
    if stem.lower().endswith(".mp3"):
        stem = stem[:-4]
    cleaned = _BRACKET_NOISE_RE.sub("", stem).strip()

    if " - " in cleaned:
        artist, title = cleaned.split(" - ", 1)
    elif "-" in cleaned:
        artist, title = cleaned.split("-", 1)
    else:
        return None

    artist_clean = artist.strip()
    title_clean = title.strip()
    if artist_clean and title_clean:
        return artist_clean, title_clean
    return None


class LyricsService:
    """Fetches artist/title metadata, queries keyless lyrics APIs, and caches lyrics."""

    LRCLIB_GET_URL = "https://lrclib.net/api/get"
    LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"
    LYRICS_OVH_BASE_URL = "https://api.lyrics.ovh/v1"

    def __init__(
        self,
        config: AppConfig,
        song_repo: SongRepository,
        request_timeout: float = 8.0,
    ) -> None:
        self.config = config
        self.song_repo = song_repo
        self.request_timeout = request_timeout

    def search_web(self, query: str) -> str | None:
        """Return the top DuckDuckGo HTML search result title for ``query``."""
        candidates = self._search_duckduckgo_raw(query, limit=1)
        if candidates:
            return candidates[0]
        print("Error searching the web")
        return None

    def _search_duckduckgo_raw(self, query: str, limit: int = 3) -> list[str]:
        """Return up to ``limit`` raw DuckDuckGo HTML result titles."""
        url = f"{self.config.search_engine}{query.replace(' ', '+')}"
        headers = {"User-Agent": "Mozilla/5.0"}
        try:
            response = requests.get(
                url, headers=headers, timeout=self.request_timeout
            )
            response.raise_for_status()
        except requests.RequestException:
            return []

        soup = BeautifulSoup(response.text, "html.parser")
        results = soup.find_all("a", class_="result__a")
        return [item.get_text().strip() for item in results[:limit] if item.get_text()]

    @staticmethod
    def _parse_genius_title(raw_title: str) -> tuple[str, str] | None:
        cleaned = raw_title.replace("Lyrics | Genius Lyrics", "")
        cleaned = cleaned.replace("Lyrics - Genius", "").strip()
        if "-" not in cleaned:
            return None
        parts = [part.strip() for part in cleaned.split("-", 1)]
        if len(parts) == 2 and parts[0] and parts[1]:
            return parts[0], parts[1]
        return None

    def fetch_from_lrclib(
        self, artist: str, song_name: str
    ) -> str | None:
        """Query the keyless LRCLIB API for plain lyrics."""
        try:
            resp = requests.get(
                self.LRCLIB_GET_URL,
                params={"artist_name": artist, "track_name": song_name},
                timeout=self.request_timeout,
            )
            if resp.status_code == 200:
                plain = (resp.json().get("plainLyrics") or "").strip()
                if plain:
                    return plain
        except (requests.RequestException, ValueError):
            pass

        try:
            search_resp = requests.get(
                self.LRCLIB_SEARCH_URL,
                params={"q": f"{artist} {song_name}"},
                timeout=self.request_timeout,
            )
            if search_resp.status_code == 200:
                items = search_resp.json()
                if isinstance(items, list):
                    for item in items:
                        plain = (item.get("plainLyrics") or "").strip()
                        if plain:
                            return plain
        except (requests.RequestException, ValueError):
            pass

        return None

    def fetch_from_lyrics_ovh(
        self, artist: str, song_name: str
    ) -> str | None:
        """Query the keyless lyrics.ovh API."""
        url = (
            f"{self.LYRICS_OVH_BASE_URL}/"
            f"{quote(artist, safe='')}/{quote(song_name, safe='')}"
        )
        try:
            resp = requests.get(url, timeout=self.request_timeout)
            if resp.status_code == 200:
                lyrics = (resp.json().get("lyrics") or "").strip()
                if lyrics:
                    return lyrics
        except (requests.RequestException, ValueError):
            pass
        return None

    def fetch_lyrics_with_fallback(
        self, artist: str, song_name: str
    ) -> tuple[str | None, str | None]:
        """Try keyless providers in order: LRCLIB -> lyrics.ovh."""
        lyrics = self.fetch_from_lrclib(artist, song_name)
        if lyrics:
            return lyrics, "lrclib"

        lyrics = self.fetch_from_lyrics_ovh(artist, song_name)
        if lyrics:
            return lyrics, "lyrics.ovh"

        return None, None

    def search_lrclib_candidates(
        self, query: str, limit: int = 3
    ) -> list[tuple[str, str]]:
        """Query LRCLIB search for candidate ``(artist, song_name)`` pairs."""
        try:
            resp = requests.get(
                self.LRCLIB_SEARCH_URL,
                params={"q": query},
                timeout=self.request_timeout,
            )
            if resp.status_code != 200:
                return []
            items = resp.json()
            if not isinstance(items, list):
                return []
            candidates: list[tuple[str, str]] = []
            for item in items:
                artist = str(item.get("artistName") or "").strip()
                track = str(item.get("trackName") or "").strip()
                if artist and track:
                    candidates.append((artist, track))
                if len(candidates) >= limit:
                    break
            return candidates
        except (requests.RequestException, ValueError):
            return []

    def get_reset_candidates(
        self, filename: str, limit: int = 3
    ) -> list[tuple[str, str]]:
        """Gather up to ``limit`` unique ``(artist, song_name)`` options."""
        stem = Path(filename).stem
        cleaned_query = _BRACKET_NOISE_RE.sub("", stem).strip() or stem
        candidates: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()

        def _add(pair: tuple[str, str] | None) -> None:
            if pair is None:
                return
            key = (pair[0].lower(), pair[1].lower())
            if key not in seen:
                seen.add(key)
                candidates.append(pair)

        for raw_title in self._search_duckduckgo_raw(
            f"{cleaned_query} Genius Lyrics", limit=limit
        ):
            _add(self._parse_genius_title(raw_title))
            if len(candidates) >= limit:
                return candidates[:limit]

        for pair in self.search_lrclib_candidates(cleaned_query, limit=limit):
            _add(pair)
            if len(candidates) >= limit:
                return candidates[:limit]

        _add(parse_artist_title_from_filename(filename))
        return candidates[:limit]

    def auto_extract_lyrics_for_song(self, file_directory: str) -> bool:
        """Automatically resolve metadata and fetch lyrics for background sync."""
        record = self.song_repo.get_song_record(file_directory)
        artist: str | None = None
        song_name: str | None = None

        if record and record.artist_name and record.song_name:
            artist, song_name = record.artist_name, record.song_name
        else:
            parsed = parse_artist_title_from_filename(file_directory)
            if parsed is not None:
                artist, song_name = parsed
            else:
                candidates = self.get_reset_candidates(
                    Path(file_directory).name, limit=1
                )
                if candidates:
                    artist, song_name = candidates[0]

        if not artist or not song_name:
            self.song_repo.mark_lyrics_error(file_directory, 1)
            return False

        lyrics, _provider = self.fetch_lyrics_with_fallback(artist, song_name)
        if lyrics:
            self.song_repo.update_lyrics(
                file_directory,
                lyrics,
                artist_name=artist,
                song_name=song_name,
            )
            return True

        self.song_repo.mark_lyrics_error(file_directory, 1)
        return False

    def song_name_artist_extraction(self, filename: str) -> None:
        """Interactively extract artist/song title and fetch lyrics for ``filename``."""
        file_directory = f"{self.config.default_directory}/{filename}"
        parsed = parse_artist_title_from_filename(filename)

        if parsed is None:
            query = filename.replace(".mp3", "")
            search_result = self.search_web(query + "Genius Lyrics")
            if search_result:
                parsed = self._parse_genius_title(search_result)

        if parsed is None:
            print("Could not extract artist and song name.")
            return

        artist, song_name = parsed
        self.song_repo.update_artist_and_song(
            file_directory, artist, song_name
        )

        if prompt_yes_no(
            f"Is this correct (yes/no)?\nArtist: {artist}\nSong name: {song_name}\n"
        ):
            self.lyric_extraction(artist, song_name, file_directory)
        else:
            print("Operation cancelled")

    def lyric_extraction(
        self, artist: str, song_name: str, file_directory: str
    ) -> bool:
        """Fetch lyrics via the multi-provider fallback chain and store in DB."""
        lyrics, provider = self.fetch_lyrics_with_fallback(artist, song_name)
        if not lyrics:
            print("Query Failure: unable to retrieve lyrics from providers.")
            self.song_repo.mark_lyrics_error(file_directory, 1)
            return False

        print(f"[Source: {provider}]")
        print(lyrics)
        self.song_repo.update_lyrics(
            file_directory,
            lyrics,
            artist_name=artist,
            song_name=song_name,
        )
        return True

    def display_lyrics(self, filename: str) -> None:
        """Print stored lyrics for ``filename`` if available."""
        file_directory = f"{self.config.default_directory}/{filename}"
        lyrics = self.song_repo.get_lyrics(file_directory)
        if lyrics is not None:
            print("\n———————— Lyrics ————————\n")
            print(lyrics)
        else:
            print("No lyrics found for this song")
