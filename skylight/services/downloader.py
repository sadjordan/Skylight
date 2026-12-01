"""YouTube search and yt-dlp MP3 download service with duplicate guards."""

from __future__ import annotations

import yt_dlp
from youtubesearchpython import VideosSearch

from skylight.cli_helpers import prompt_yes_no
from skylight.config import AppConfig
from skylight.db.song_repository import SongRepository
from skylight.services.duplicates import DuplicateDetector


def _extract_artist_title_from_info(
    title: str, info: dict | None = None
) -> tuple[str | None, str | None]:
    """Extract ``(artist, song_name)`` from yt-dlp metadata or video title."""
    if info:
        artist = info.get("artist") or info.get("creator")
        track = info.get("track")
        if artist and track:
            return str(artist).strip(), str(track).strip()

    if " - " in title:
        artist_part, song_part = title.split(" - ", 1)
        return artist_part.strip() or None, song_part.strip() or None
    return None, title.strip() or None


class YouTubeDownloader:
    """Handles searching YouTube and downloading MP3 audio via ``yt-dlp``."""

    def __init__(
        self,
        config: AppConfig,
        song_repo: SongRepository,
        duplicate_detector: DuplicateDetector | None = None,
    ) -> None:
        self.config = config
        self.song_repo = song_repo
        self.duplicate_detector = duplicate_detector

    def search_videos(self, query: str, limit: int = 10) -> dict:
        """Search YouTube for ``query`` and return raw ``VideosSearch`` results."""
        yt_search = VideosSearch(query, limit=limit)
        return yt_search.result()

    def _confirm_if_duplicate(self, link: str, title: str) -> bool:
        """Warn if ``link`` or ``title`` resembles an existing track."""
        if self.duplicate_detector is None:
            return True
        url_matches, title_matches = (
            self.duplicate_detector.check_download_duplicate(link, title)
        )
        if not url_matches and not title_matches:
            return True

        print("\nWarning: Potential duplicate detected in library:")
        for path in url_matches:
            print(f"  - Same source URL/video ID: {path}")
        for path, score in title_matches:
            print(f"  - Similar title ({score:.0f}%): {path}")

        return prompt_yes_no("Download anyway? (yes/no)\n")

    def download_audio_and_register(
        self, link: str, title: str, info: dict | None = None
    ) -> bool:
        """Download ``link`` as MP3 into ``music/`` and register it in SQLite."""
        if not self._confirm_if_duplicate(link, title):
            print("Operation cancelled")
            return False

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
            artist_name, song_name = _extract_artist_title_from_info(
                title, info=info
            )
            self.song_repo.add_downloaded_song(
                file_path,
                link,
                artist_name=artist_name,
                song_name=song_name,
            )
        return True

    def download_song_from_link(self, link: str) -> None:
        """Inspect a YouTube link, confirm with the user, and download if accepted."""
        with yt_dlp.YoutubeDL({}) as ydl:
            video_details = ydl.extract_info(link, download=False)

        title = video_details["title"]
        if prompt_yes_no(f"Would you like to download {title} (yes/no)\n?"):
            self.download_audio_and_register(link, title, info=video_details)
        else:
            print("Operation cancelled")
