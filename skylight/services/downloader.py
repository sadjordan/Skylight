"""YouTube search and yt-dlp MP3 download service."""

from __future__ import annotations

import yt_dlp
from youtubesearchpython import VideosSearch

from skylight.config import AppConfig
from skylight.db.song_repository import SongRepository


class YouTubeDownloader:
    """Handles searching YouTube and downloading MP3 audio via ``yt-dlp``."""

    def __init__(self, config: AppConfig, song_repo: SongRepository) -> None:
        self.config = config
        self.song_repo = song_repo

    def search_videos(self, query: str, limit: int = 10) -> dict:
        """Search YouTube for ``query`` and return raw ``VideosSearch`` results."""
        yt_search = VideosSearch(query, limit=limit)
        return yt_search.result()

    def download_audio_and_register(self, link: str, title: str) -> None:
        """Download ``link`` as MP3 into ``music/`` and register it in SQLite."""
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": f"{self.config.default_directory}/%(title)s.%(ext)s",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([link])
            print("\nDownload complete!")
            file_path = f"{self.config.default_directory}/{title}.mp3"
            self.song_repo.add_downloaded_song(file_path, link)

    def download_song_from_link(self, link: str) -> None:
        """Inspect a YouTube link, confirm with the user, and download if accepted."""
        with yt_dlp.YoutubeDL({}) as ydl:
            video_details = ydl.extract_info(link, download=False)

        response = input(
            f"Would you like to download {video_details['title']} (yes/no) \n?"
        )
        if response.lower() == "yes":
            self.download_audio_and_register(link, video_details["title"])
        else:
            print("Operation cancelled")

