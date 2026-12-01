"""SQLite database connection management, UTC helpers, and schema setup."""

from __future__ import annotations

import datetime
import sqlite3
from contextlib import contextmanager
from typing import Iterator


def utc_now_str() -> str:
    """Return current UTC timestamp formatted as ``YYYY-MM-DD HH:MM:SS``."""
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """Manages SQLite connections and table initialization for Skylight."""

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

    def initialize(self) -> None:
        """Create required tables if they do not already exist."""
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
                    last_listened_to TEXT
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
                    deleted INTEGER DEFAULT 0
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS listening_log (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                    song TEXT NOT NULL,
                    date_time TEXT NOT NULL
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
            conn.commit()

    def ensure_playlist_deleted_column(self) -> None:
        """Legacy helper matching the ``test2`` migration statement."""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "ALTER TABLE playlist ADD COLUMN deleted INTEGER DEFAULT 0;"
            )
            conn.commit()
