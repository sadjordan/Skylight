"""SQLite database connection management, UTC helpers, and schema setup."""

from __future__ import annotations

import datetime
import sqlite3
from contextlib import contextmanager
from typing import Iterator


def utc_now_str() -> str:
    """Return current UTC timestamp formatted as ``YYYY-MM-DD HH:MM:SS``."""
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M:%S")


def utc_days_ago_str(days: int) -> str:
    """Return UTC timestamp ``days`` ago formatted as ``YYYY-MM-DD HH:MM:SS``."""
    dt = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=days)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """Manages SQLite connections, schema initialization, and safe migrations."""

    def __init__(self, db_file: str, timeout: float = 10.0) -> None:
        self.db_file = db_file
        self.timeout = timeout

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a managed SQLite connection that closes on exit."""
        conn = sqlite3.connect(self.db_file, timeout=self.timeout)
        try:
            yield conn
        finally:
            conn.close()

    @staticmethod
    def _ensure_columns(
        cursor: sqlite3.Cursor,
        table: str,
        columns: list[tuple[str, str]],
    ) -> set[str]:
        """Add missing columns to ``table`` and return the set of newly added names."""
        cursor.execute(f"PRAGMA table_info({table})")
        existing = {row[1] for row in cursor.fetchall()}
        added: set[str] = set()
        for col_name, col_def in columns:
            if col_name not in existing:
                cursor.execute(
                    f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"
                )
                added.add(col_name)
        return added

    def initialize(self) -> None:
        """Create required tables and apply idempotent column migrations."""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS allsongs (
                    song_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                    file_directory TEXT NOT NULL,
                    lyrics TEXT,
                    artist_name TEXT,
                    song_name TEXT,
                    error INTEGER,
                    downloaded_from TEXT,
                    times_listened INTEGER DEFAULT 0,
                    times_skipped INTEGER DEFAULT 0,
                    last_listened_to TEXT,
                    skips_next INTEGER DEFAULT 0,
                    skips_shuffle INTEGER DEFAULT 0,
                    skips_play_other INTEGER DEFAULT 0,
                    skips_playlist_switch INTEGER DEFAULT 0,
                    consecutive_skips INTEGER DEFAULT 0,
                    point_cooldown_until INTEGER DEFAULT 0,
                    random_cooldown_until INTEGER DEFAULT 0
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS playlist (
                    playlist_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                    playlist_name TEXT NOT NULL,
                    playlist_song TEXT,
                    playlist_description TEXT,
                    playlist_created_on TEXT NOT NULL,
                    playlist_switched_to INTEGER NOT NULL,
                    playlist_songs_listened INTEGER NOT NULL,
                    playlist_last_accessed TEXT,
                    deleted INTEGER DEFAULT 0,
                    smart_queue_enabled INTEGER DEFAULT 0,
                    playlist_type TEXT DEFAULT 'playlist',
                    artist_name TEXT,
                    album_download_error INTEGER NOT NULL DEFAULT 0,
                    album_tracks_json TEXT
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS listening_log (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                    song TEXT NOT NULL,
                    date_time TEXT NOT NULL,
                    event_type TEXT DEFAULT 'legacy_listen',
                    artist_name TEXT
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                    action TEXT NOT NULL,
                    date_time TEXT NOT NULL
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY NOT NULL,
                    value TEXT NOT NULL
                )
                """
            )

            self._ensure_columns(
                cursor,
                "allsongs",
                [
                    ("skips_next", "INTEGER DEFAULT 0"),
                    ("skips_shuffle", "INTEGER DEFAULT 0"),
                    ("skips_play_other", "INTEGER DEFAULT 0"),
                    ("skips_playlist_switch", "INTEGER DEFAULT 0"),
                    ("consecutive_skips", "INTEGER DEFAULT 0"),
                    ("point_cooldown_until", "INTEGER DEFAULT 0"),
                    ("random_cooldown_until", "INTEGER DEFAULT 0"),
                ],
            )
            added_pl_cols = self._ensure_columns(
                cursor,
                "playlist",
                [
                    ("smart_queue_enabled", "INTEGER DEFAULT 0"),
                    ("playlist_type", "TEXT DEFAULT 'playlist'"),
                    ("artist_name", "TEXT"),
                    ("album_download_error", "INTEGER NOT NULL DEFAULT 0"),
                    ("album_tracks_json", "TEXT"),
                ],
            )
            if "smart_queue_enabled" in added_pl_cols:
                cursor.execute(
                    """
                    UPDATE playlist
                    SET smart_queue_enabled = 1
                    WHERE playlist_name = 'default'
                    """
                )

            self._ensure_columns(
                cursor,
                "listening_log",
                [
                    ("event_type", "TEXT DEFAULT 'legacy_listen'"),
                    ("artist_name", "TEXT"),
                ],
            )

            cursor.execute(
                """
                INSERT OR IGNORE INTO app_state (key, value)
                VALUES ('global_play_seq', '0')
                """
            )
            conn.commit()

    def ensure_playlist_deleted_column(self) -> None:
        """Legacy helper matching the ``test2`` migration statement."""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "ALTER TABLE playlist ADD COLUMN deleted INTEGER DEFAULT 0;"
            )
            conn.commit()
