"""YouTube search and yt-dlp MP3 download service with duplicate guards."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

import yt_dlp
from yt_dlp.cookies import SUPPORTED_BROWSERS
from yt_dlp.utils import DownloadError
from youtubesearchpython import VideosSearch

from skylight.cli_helpers import prompt_yes_no
from skylight.config import AppConfig
from skylight.db.song_repository import SongRepository
from skylight.services.album_service import sanitize_filename_component
from skylight.services.duplicates import DuplicateDetector


class YouTubeAuthenticationRequiredError(RuntimeError):
    """Raised when YouTube requires an authenticated browser session."""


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

    COOKIE_BROWSER_SOURCES = tuple(sorted(SUPPORTED_BROWSERS))
    _MAX_TRANSIENT_RETRIES = 2
    _RETRYABLE_ERROR_MARKERS = (
        "the page needs to be reloaded",
        "temporarily unavailable",
        "timed out",
        "timeout",
        "connection reset",
        "connection aborted",
        "remote end closed connection",
        "network is unreachable",
        "http error 429",
        "http error 500",
        "http error 502",
        "http error 503",
        "http error 504",
    )
    _AUTH_ERROR_MARKERS = (
        "sign in to confirm",
        "login required",
        "authentication required",
    )
    _CLIENT_STRATEGIES: tuple[list[str] | None, ...] = (
        None,
        ["android_vr", "android"],
        ["tv_simply", "ios"],
    )
    _COOKIE_CLIENT_STRATEGIES: tuple[list[str] | None, ...] = (
        ["web_safari", "tv"],
        None,
        ["mweb"],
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
        self.cookies_from_browser: str | None = None

    def set_browser_cookies(self, browser: str | None) -> None:
        """Enable or disable yt-dlp browser-cookie use for this app session."""
        if browser is None:
            self.cookies_from_browser = None
            return
        normalized = browser.strip().lower()
        if normalized not in self.COOKIE_BROWSER_SOURCES:
            raise ValueError(f"Unsupported browser: {browser}")
        self.cookies_from_browser = normalized

    def _base_ydl_opts(
        self, player_clients: list[str] | None = None
    ) -> dict:
        opts: dict = {
            "remote_components": ["ejs:github"],
        }
        js_runtimes = build_js_runtimes()
        if js_runtimes:
            opts["js_runtimes"] = js_runtimes
        if player_clients is not None:
            opts["extractor_args"] = {
                "youtube": {"player_client": player_clients}
            }
        if self.cookies_from_browser is not None:
            opts["cookiesfrombrowser"] = (self.cookies_from_browser,)
        return opts

    def _active_client_strategies(self) -> tuple[list[str] | None, ...]:
        if self.cookies_from_browser is None:
            return self._CLIENT_STRATEGIES
        return self._COOKIE_CLIENT_STRATEGIES

    @classmethod
    def _is_authentication_error(cls, error: Exception | None) -> bool:
        message = str(error).casefold()
        return any(marker in message for marker in cls._AUTH_ERROR_MARKERS)

    @classmethod
    def _is_retryable_download_error(cls, error: Exception) -> bool:
        message = str(error).casefold()
        return any(marker in message for marker in cls._RETRYABLE_ERROR_MARKERS)

    def _authentication_error(
        self, error: Exception
    ) -> YouTubeAuthenticationRequiredError:
        detail = str(error).strip()
        if self.cookies_from_browser is None:
            message = (
                "YouTube requires sign-in. Sign in to your account in a browser, "
                "then run `youtube auth <browser>` and retry. Browser cookies are "
                "used only after you explicitly enable them for this app session."
            )
        else:
            message = (
                f"YouTube still requires sign-in using {self.cookies_from_browser}. "
                "Check that browser is signed in, then retry."
            )
        if detail:
            message = f"{message} yt-dlp reported: {detail}"
        return YouTubeAuthenticationRequiredError(message)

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
        normalized: list[dict[str, Any]] = []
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
                    "channel": str(
                        entry.get("channel") or entry.get("uploader") or ""
                    ),
                    "duration": entry.get("duration"),
                }
            )
        return {"result": normalized}

    @staticmethod
    def _normalize_videos_search_result(raw: dict) -> dict:
        normalized: list[dict[str, Any]] = []
        for item in raw.get("result") or []:
            channel_info = item.get("channel")
            if isinstance(channel_info, dict):
                channel_name = str(channel_info.get("name") or "")
            else:
                channel_name = str(channel_info or "")
            normalized.append(
                {
                    **item,
                    "title": str(item.get("title") or "Unknown Title"),
                    "link": str(item.get("link") or ""),
                    "channel": channel_name,
                    "duration": item.get("duration"),
                }
            )
        return {"result": normalized}

    def search_videos(self, query: str, limit: int = 10) -> dict:
        """Search YouTube via ``VideosSearch``, falling back to ``yt_dlp``."""
        try:
            yt_search = VideosSearch(query, limit=limit)
            result = yt_search.result()
            if result and result.get("result"):
                return self._normalize_videos_search_result(result)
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
        self, ydl: yt_dlp.YoutubeDL, info: dict | None, fallback_path: str
    ) -> str:
        """Resolve the actual ``.mp3`` file path written by ``yt-dlp``."""
        if info:
            try:
                prepared = ydl.prepare_filename(info)
                if isinstance(prepared, str) and prepared:
                    return str(Path(prepared).with_suffix(".mp3"))
            except Exception:
                pass
        return fallback_path

    def _run_ytdlp_download(
        self,
        link: str,
        outtmpl: str,
        fallback_mp3_path: str,
    ) -> tuple[str, dict | None]:
        """Download ``link`` as MP3 with multi-client retry strategies."""
        last_error: Exception | None = None
        authentication_error: Exception | None = None
        for clients in self._active_client_strategies():
            ydl_opts = {
                **self._base_ydl_opts(player_clients=clients),
                "format": "bestaudio[ext!=mhtml]/bestaudio/best",
                "outtmpl": outtmpl,
                "postprocessors": [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }
                ],
            }
            for attempt in range(self._MAX_TRANSIENT_RETRIES + 1):
                try:
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        extracted = ydl.extract_info(link, download=True)
                        effective_info = (
                            extracted if isinstance(extracted, dict) else None
                        )
                        file_path = self._resolve_downloaded_path(
                            ydl, effective_info, fallback_mp3_path
                        )
                    return file_path, effective_info
                except DownloadError as exc:
                    last_error = exc
                    if self._is_authentication_error(exc):
                        authentication_error = exc
                        break
                    if (
                        not self._is_retryable_download_error(exc)
                        or attempt >= self._MAX_TRANSIENT_RETRIES
                    ):
                        break
                    time.sleep(0.5 * (2**attempt))

        if authentication_error is not None:
            raise self._authentication_error(
                authentication_error
            ) from authentication_error
        msg = f"All YouTube download strategies failed ({last_error})."
        err_lower = str(last_error).casefold()
        if (
            "requested format is not available" in err_lower
            or "signature extraction failed" in err_lower
            or "no longer supported" in err_lower
        ):
            msg += (
                ' Ensure yt-dlp[default] (yt-dlp-ejs) is up to date in your '
                'active venv: `pip install -U "yt-dlp[default]"`.'
            )
        raise RuntimeError(msg) from last_error

    def download_audio_and_register(
        self, link: str, title: str, info: dict | None = None
    ) -> bool:
        """Download ``link`` as MP3 into ``music/`` and register it in SQLite."""
        if not self._confirm_if_duplicate(link, title):
            print("Operation cancelled")
            return False

        outtmpl = f"{self.config.default_directory}/%(title)s.%(ext)s"
        fallback_path = f"{self.config.default_directory}/{title}.mp3"
        file_path, extracted_info = self._run_ytdlp_download(
            link, outtmpl, fallback_path
        )
        print("\nDownload complete!")

        effective_info = extracted_info if extracted_info is not None else info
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

    def download_album_track(
        self, link: str, artist_name: str, song_name: str
    ) -> str:
        """Download an album track with canonical ``Artist - Song.mp3`` naming."""
        safe_artist = sanitize_filename_component(artist_name)
        safe_song = sanitize_filename_component(song_name)
        stem = (
            f"{safe_artist} - {safe_song}"
            if safe_artist
            else safe_song or "Track"
        )
        outtmpl = f"{self.config.default_directory}/{stem}.%(ext)s"
        canonical_mp3 = f"{self.config.default_directory}/{stem}.mp3"
        file_path, _info = self._run_ytdlp_download(
            link, outtmpl, canonical_mp3
        )
        return self.song_repo.add_downloaded_song(
            file_path,
            link,
            artist_name=artist_name,
            song_name=song_name,
        )

    def download_song_from_link(self, link: str) -> None:
        """Inspect a YouTube link, confirm with the user, and download if accepted."""
        video_details: dict | None = None
        last_error: Exception | None = None
        authentication_error: Exception | None = None
        for clients in self._active_client_strategies():
            try:
                with yt_dlp.YoutubeDL(
                    self._base_ydl_opts(player_clients=clients)
                ) as ydl:
                    video_details = ydl.extract_info(link, download=False)
                break
            except DownloadError as exc:
                last_error = exc
                if self._is_authentication_error(exc):
                    authentication_error = exc
                continue

        if not video_details:
            if authentication_error is not None:
                raise self._authentication_error(
                    authentication_error
                ) from authentication_error
            raise RuntimeError(
                f"Failed to fetch video details ({last_error})."
            ) from last_error

        title = video_details["title"]
        if prompt_yes_no(f"Would you like to download {title} (yes/no)\n?"):
            self.download_audio_and_register(link, title, info=video_details)
        else:
            print("Operation cancelled")
