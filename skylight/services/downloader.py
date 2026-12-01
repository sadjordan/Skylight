"""YouTube search and yt-dlp MP3 download service with duplicate guards."""

from __future__ import annotations

import shutil
from pathlib import Path

import yt_dlp
from yt_dlp.utils import DownloadError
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


def build_js_runtimes() -> dict[str, dict[str, str | None]]:
    """Detect available JS runtimes (deno/node) for yt-dlp challenge solving."""
    runtimes: dict[str, dict[str, str | None]] = {}
    deno_path = shutil.which("deno")
    node_path = shutil.which("node")
    if deno_path:
        runtimes["deno"] = {"path": deno_path}
    if node_path:
        runtimes["node"] = {"path": node_path}
    return runtimes


class YouTubeDownloader:
    """Handles searching YouTube and downloading MP3 audio via ``yt-dlp``."""

    _CLIENT_STRATEGIES: tuple[list[str] | None, ...] = (
        None,
        ["android_vr", "android", "web_safari"],
        ["mweb", "tv_embedded"],
    )

    def __init__(
        self,
        config: AppConfig,
        song_repo: SongRepository,
        duplicate_detector: DuplicateDetector | None = None,
    ) -> None:
        self.config = config
        self.song_repo = song_repo
        self.duplicate_detector = duplicate_detector

    def _base_ydl_opts(
        self, player_clients: list[str] | None = None
    ) -> dict:
        opts: dict = {}
        js_runtimes = build_js_runtimes()
        if js_runtimes:
            opts["js_runtimes"] = js_runtimes
        if player_clients is not None:
            opts["extractor_args"] = {
                "youtube": {"player_client": player_clients}
            }
        return opts

    def _search_via_ytdlp(self, query: str, limit: int = 10) -> dict:
        """Fallback YouTube search using yt-dlp ``ytsearch``."""
        opts = {
            **self._base_ydl_opts(),
            "quiet": True,
            "extract_flat": True,
            "skip_download": True,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
        entries = (info or {}).get("entries") or []
        normalized: list[dict[str, str]] = []
        for entry in entries:
            if not entry:
                continue
            vid_url = entry.get("webpage_url") or entry.get("url") or ""
            if vid_url and not vid_url.startswith("http"):
                vid_url = f"https://www.youtube.com/watch?v={vid_url}"
            normalized.append(
                {
                    "title": str(entry.get("title") or "Unknown Title"),
                    "link": str(vid_url),
                }
            )
        return {"result": normalized}

    def search_videos(self, query: str, limit: int = 10) -> dict:
        """Search YouTube via ``VideosSearch``, falling back to ``yt_dlp``."""
        try:
            yt_search = VideosSearch(query, limit=limit)
            result = yt_search.result()
            if result and result.get("result"):
                return result
        except Exception:
            pass
        return self._search_via_ytdlp(query, limit=limit)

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

    def _resolve_downloaded_path(
        self, ydl: yt_dlp.YoutubeDL, info: dict | None, fallback_title: str
    ) -> str:
        """Resolve the actual ``.mp3`` file path written by ``yt-dlp``."""
        if info:
            try:
                prepared = ydl.prepare_filename(info)
                if isinstance(prepared, str) and prepared:
                    mp3_path = str(Path(prepared).with_suffix(".mp3"))
                    if Path(mp3_path).exists():
                        return mp3_path
                    return mp3_path
            except Exception:
                pass
        return f"{self.config.default_directory}/{fallback_title}.mp3"

    def download_audio_and_register(
        self, link: str, title: str, info: dict | None = None
    ) -> bool:
        """Download ``link`` as MP3 into ``music/`` and register it in SQLite."""
        if not self._confirm_if_duplicate(link, title):
            print("Operation cancelled")
            return False

        last_error: Exception | None = None
        for clients in self._CLIENT_STRATEGIES:
            ydl_opts = {
                **self._base_ydl_opts(player_clients=clients),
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
            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    extracted = ydl.extract_info(link, download=True)
                    print("\nDownload complete!")
                    effective_info = (
                        extracted if isinstance(extracted, dict) else info
                    )
                    file_path = self._resolve_downloaded_path(
                        ydl, effective_info, title
                    )
                    artist_name, song_name = _extract_artist_title_from_info(
                        title, info=effective_info
                    )
                    self.song_repo.add_downloaded_song(
                        file_path,
                        link,
                        artist_name=artist_name,
                        song_name=song_name,
                    )
                return True
            except DownloadError as exc:
                last_error = exc
                continue

        raise RuntimeError(
            f"All YouTube download strategies failed ({last_error}). "
            "Try updating yt-dlp in your active venv (`pip install -U yt-dlp`)."
        ) from last_error

    def download_song_from_link(self, link: str) -> None:
        """Inspect a YouTube link, confirm with the user, and download if accepted."""
        video_details: dict | None = None
        last_error: Exception | None = None
        for clients in self._CLIENT_STRATEGIES:
            try:
                with yt_dlp.YoutubeDL(
                    self._base_ydl_opts(player_clients=clients)
                ) as ydl:
                    video_details = ydl.extract_info(link, download=False)
                break
            except DownloadError as exc:
                last_error = exc
                continue

        if not video_details:
            raise RuntimeError(
                f"Failed to fetch video details ({last_error}). "
                "Try updating yt-dlp in your active venv (`pip install -U yt-dlp`)."
            ) from last_error

        title = video_details["title"]
        if prompt_yes_no(f"Would you like to download {title} (yes/no)\n?"):
            self.download_audio_and_register(link, title, info=video_details)
        else:
            print("Operation cancelled")
