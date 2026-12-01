"""Duplicate song detection for downloads and the local music library."""

from __future__ import annotations

import hashlib
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from rapidfuzz import fuzz

from skylight.db.song_repository import SongRepository

_NOISE_TAG_RE = re.compile(
    r"[\(\[][^\)\]]*(?:official|video|audio|lyric|lyrics|visualizer|hd|4k|mv|remaster|live|feat\.?|ft\.?)[^\)\]]*[\)\]]",
    re.IGNORECASE,
)
_PUNCT_RE = re.compile(r"[^a-z0-9\s]")


def extract_youtube_video_id(url: str | None) -> str | None:
    """Extract canonical YouTube video ID from common watch/short/share URLs."""
    if not url:
        return None
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]

    if host == "youtu.be":
        vid = parsed.path.lstrip("/").split("/")[0]
        return vid or None

    if host in ("youtube.com", "m.youtube.com", "music.youtube.com"):
        if parsed.path == "/watch":
            vals = parse_qs(parsed.query).get("v")
            return vals[0] if vals else None
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live"):
            return parts[1]
    return None


def normalize_song_title(filename_or_title: str) -> str:
    """Normalize a song title/filename for duplicate comparison."""
    stem = Path(filename_or_title).name
    if stem.lower().endswith(".mp3"):
        stem = stem[:-4]
    cleaned = _NOISE_TAG_RE.sub(" ", stem)
    cleaned = cleaned.lower()
    cleaned = _PUNCT_RE.sub(" ", cleaned)
    return " ".join(cleaned.split())


@dataclass(frozen=True)
class DuplicateReport:
    """Results from scanning the music directory for duplicates."""

    exact_groups: list[list[str]]
    near_title_pairs: list[tuple[str, str, float]]


class DuplicateDetector:
    """Detects duplicate songs before download and across the music folder."""

    def __init__(self, song_repo: SongRepository) -> None:
        self.song_repo = song_repo

    def check_download_duplicate(
        self, link: str, title: str, title_threshold: int = 85
    ) -> tuple[list[str], list[tuple[str, float]]]:
        """Check ``allsongs`` for matching URL/video ID or very similar titles."""
        songs = self.song_repo.list_all_songs()
        target_vid = extract_youtube_video_id(link)
        norm_title = normalize_song_title(title)

        url_matches: list[str] = []
        title_matches: list[tuple[str, float]] = []

        for song in songs:
            if song.downloaded_from:
                existing_vid = extract_youtube_video_id(song.downloaded_from)
                if song.downloaded_from.strip() == link.strip() or (
                    target_vid is not None and existing_vid == target_vid
                ):
                    url_matches.append(song.file_directory)
                    continue

            candidate_norm = normalize_song_title(song.file_directory)
            if norm_title and candidate_norm:
                score = float(fuzz.token_sort_ratio(norm_title, candidate_norm))
                if score >= title_threshold:
                    title_matches.append((song.file_directory, score))

        return url_matches, title_matches

    @staticmethod
    def _sha256_file(path: Path, chunk_size: int = 65536) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            while chunk := fh.read(chunk_size):
                digest.update(chunk)
        return digest.hexdigest()

    def find_exact_file_duplicates(self, music_dir: str) -> list[list[str]]:
        """Find groups of ``.mp3`` files in ``music_dir`` with identical SHA-256."""
        root = Path(music_dir)
        if not root.is_dir():
            return []

        by_size: dict[int, list[Path]] = defaultdict(list)
        for entry in sorted(root.iterdir()):
            if entry.is_file() and entry.suffix.lower() == ".mp3":
                by_size[entry.stat().st_size].append(entry)

        by_hash: dict[str, list[str]] = defaultdict(list)
        for paths in by_size.values():
            if len(paths) < 2:
                continue
            for path in paths:
                by_hash[self._sha256_file(path)].append(str(path))

        return [group for group in by_hash.values() if len(group) > 1]

    def find_near_title_duplicates(
        self, music_dir: str, threshold: int = 85
    ) -> list[tuple[str, str, float]]:
        """Find pairs of ``.mp3`` filenames with normalized similarity >= ``threshold``."""
        root = Path(music_dir)
        if not root.is_dir():
            return []

        files = sorted(
            entry.name
            for entry in root.iterdir()
            if entry.is_file() and entry.suffix.lower() == ".mp3"
        )
        normalized = [normalize_song_title(name) for name in files]

        matches: list[tuple[str, str, float]] = []
        for i in range(len(files)):
            if not normalized[i]:
                continue
            for j in range(i + 1, len(files)):
                if not normalized[j]:
                    continue
                score = float(
                    fuzz.token_sort_ratio(normalized[i], normalized[j])
                )
                if score >= threshold:
                    matches.append((files[i], files[j], score))

        return matches

    def scan_library(
        self, music_dir: str, title_threshold: int = 85
    ) -> DuplicateReport:
        """Run both exact binary and near-title duplicate scans."""
        return DuplicateReport(
            exact_groups=self.find_exact_file_duplicates(music_dir),
            near_title_pairs=self.find_near_title_duplicates(
                music_dir, threshold=title_threshold
            ),
        )

