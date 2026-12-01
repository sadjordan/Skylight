"""SQLite database connection management and schema initialization."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator


class Database:
    """Manages SQLite connections and table initialization for Skylight."""

    def __init__(self, db_file: str) -> None:
        self.db_file = db_file

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a managed SQLite connection that closes on exit."""
        conn = sqlite3.connect(self.db_file)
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
            conn.commit()

    def ensure_playlist_deleted_column(self) -> None:
        """Legacy helper matching the ``test2`` migration statement."""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "ALTER TABLE playlist ADD COLUMN deleted INTEGER DEFAULT 0;"
            )
            conn.commit()

