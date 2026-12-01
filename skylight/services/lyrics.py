"""Web metadata lookup and lyrics retrieval service."""

from __future__ import annotations

import requests
from bs4 import BeautifulSoup

from skylight.config import AppConfig
from skylight.db.song_repository import SongRepository


class LyricsService:
    """Fetches artist/title metadata, queries lyrics.ovh, and caches lyrics."""

    def __init__(self, config: AppConfig, song_repo: SongRepository) -> None:
        self.config = config
        self.song_repo = song_repo

    def search_web(self, query: str) -> str | None:
        """Return the top DuckDuckGo HTML search result title for ``query``."""
        url = f"{self.config.search_engine}{query.replace(' ', '+')}"
        headers = {"User-Agent": "Mozilla/5.0"}

        response = requests.get(url, headers=headers)
        soup = BeautifulSoup(response.text, "html.parser")
        results = soup.find_all("a", class_="result__a")

        if results:
            return results[0].text
        print("Error searching the web")
        return None

    def song_name_artist_extraction(self, filename: str) -> None:
        """Infer artist and song title via Genius search, confirm, and fetch lyrics."""
        query = filename.replace(".mp3", "")
        search_result = self.search_web(query + "Genius Lyrics")
        print(search_result)
        search_result = search_result.replace("Lyrics | Genius Lyrics", "")
        search_result = search_result.replace("Lyrics - Genius", "")
        print(search_result)
        song_details = [detail.strip() for detail in search_result.split("-")]
        print(song_details)

        file_directory = f"{self.config.default_directory}/{filename}"
        self.song_repo.update_artist_and_song(
            file_directory, song_details[0], song_details[1]
        )

        confirmation = input(
            f"Is this correct (yes/no)?\n"
            f"Artist: {song_details[0]}\n"
            f"Song name: {song_details[1]}\n"
        )
        if confirmation.lower() == "yes":
            try:
                self.lyric_extraction(
                    song_details[0], song_details[1], file_directory
                )
            except Exception as exc:
                print(f"Error: {exc}")
        else:
            print("Operation cancelled")

    def lyric_extraction(
        self, artist: str, song_name: str, file_directory: str
    ) -> None:
        """Fetch lyrics from lyrics.ovh and save them to ``allsongs``."""
        response = requests.get(
            f"https://api.lyrics.ovh/v1/{artist}/{song_name}"
        )
        print(response)

        if response.status_code != 200:
            print("Query Failure")
            return

        lyrics = response.json().get("lyrics", "")
        print(lyrics)
        self.song_repo.update_lyrics(file_directory, lyrics)

    def display_lyrics(self, filename: str) -> None:
        """Print stored lyrics for ``filename`` if available."""
        file_directory = f"{self.config.default_directory}/{filename}"
        lyrics = self.song_repo.get_lyrics(file_directory)
        if lyrics is not None:
            print("\n———————— Lyrics ————————\n")
            print(lyrics)
        else:
            print("No lyrics found for this song")

