"""Repository for ``allsongs`` database operations, skip telemetry, and cooldowns."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import unquote

from skylight.db.database import Database, utc_now_str

_SONG_SELECT_COLS = """
    song_id, file_directory, lyrics, artist_name, song_name,
    error, downloaded_from,
    COALESCE(times_listened, 0),
    COALESCE(times_skipped, 0),
    last_listened_to,
    COALESCE(skips_next, 0),
    COALESCE(skips_shuffle, 0),
    COALESCE(skips_play_other, 0),
    COALESCE(skips_playlist_switch, 0),
    COALESCE(consecutive_skips, 0),
    COALESCE(point_cooldown_until, 0),
    COALESCE(random_cooldown_until, 0)
"""

_SKIP_COLUMN_MAP = {
    "skip_next": "skips_next",
    "skip_shuffle": "skips_shuffle",
    "skip_play_other": "skips_play_other",
    "skip_playlist_switch": "skips_playlist_switch",
}


@dataclass(frozen=True)
class SongRecord:
    """Structured metadata representation for a row in ``allsongs``."""

    song_id: int
    file_directory: str
    lyrics: str | None
    artist_name: str | None
    song_name: str | None
    error: int | None
    downloaded_from: str | None
    times_listened: int
    times_skipped: int
    last_listened_to: str | None
    skips_next: int = 0
    skips_shuffle: int = 0
    skips_play_other: int = 0
    skips_playlist_switch: int = 0
    consecutive_skips: int = 0
    point_cooldown_until: int = 0
    random_cooldown_until: int = 0


class SongRepository:
    """Encapsulates queries and mutations for the ``allsongs`` table."""

    def __init__(self, db: Database, default_playlist: str = "default") -> None:
        self.db = db
        self.default_playlist = default_playlist

    def sync_directory(self, music_dir: str) -> int:
        """Scan ``music_dir`` for MP3s and register any untracked files."""
        if not os.path.isdir(music_dir):
            return 0

        songs = sorted(f for f in os.listdir(music_dir) if f.endswith(".mp3"))
        disk_paths = [os.path.join(music_dir, unquote(song)) for song in songs]

        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT file_directory FROM allsongs")
            db_file_set = {row[0] for row in cursor.fetchall()}

            new_song_ids: list[str] = []
            for path in disk_paths:
                if path not in db_file_set:
                    cursor.execute(
                        """
                        INSERT INTO allsongs (file_directory)
                        VALUES (?)
                        """,
                        (path,),
                    )
                    new_song_ids.append(str(cursor.lastrowid))
                    db_file_set.add(path)

            if new_song_ids:
                cursor.execute(
                    """
                    SELECT playlist_song FROM playlist
                    WHERE playlist_name = ?
                    """,
                    (self.default_playlist,),
                )
                row = cursor.fetchone()
                if row is not None:
                    existing = row[0] or ""
                    updated = existing + "".join(f"{pk}," for pk in new_song_ids)
                    cursor.execute(
                        """
                        UPDATE playlist
                        SET playlist_song = ?
                        WHERE playlist_name = ?
                        """,
                        (updated, self.default_playlist),
                    )

            conn.commit()

        added_count = len(new_song_ids)
        if added_count > 0:
            print(f"Songs added to database: {added_count}")
        return added_count

    def add_song_to_default_playlist(self, file_directory: str) -> None:
        """Append a song's primary key to the default playlist string."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT song_id FROM allsongs
                WHERE file_directory = ?
                """,
                (file_directory,),
            )
            row = cursor.fetchone()
            if row is None:
                return
            song_pk = str(row[0])

            cursor.execute(
                """
                SELECT playlist_song FROM playlist
                WHERE playlist_name = ?
                """,
                (self.default_playlist,),
            )
            pl_row = cursor.fetchone()
            if pl_row is None:
                return
            playlist_songs = pl_row[0] or ""
            existing_ids = [item for item in playlist_songs.split(",") if item]
            if song_pk not in existing_ids:
                existing_ids.append(song_pk)
            updated = ",".join(existing_ids) + "," if existing_ids else ""

            cursor.execute(
                """
                UPDATE playlist
                SET playlist_song = ?
                WHERE playlist_name = ?
                """,
                (updated, self.default_playlist),
            )
            conn.commit()

    def add_downloaded_song(
        self,
        file_path: str,
        download_link: str,
        artist_name: str | None = None,
        song_name: str | None = None,
    ) -> str:
        """Insert a downloaded song record, append to default, and return ``song_id``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO allsongs (
                    file_directory, downloaded_from, artist_name, song_name
                )
                VALUES (?, ?, ?, ?)
                """,
                (file_path, download_link, artist_name, song_name),
            )
            song_id = str(cursor.lastrowid)
            conn.commit()

        self.add_song_to_default_playlist(file_path)
        return song_id

    def find_existing_song_by_artist_title(
        self, artist_name: str, song_name: str
    ) -> SongRecord | None:
        """Return an existing ``SongRecord`` matching normalized artist and title."""
        norm_artist = artist_name.strip().lower()
        norm_title = song_name.strip().lower()
        if not norm_artist or not norm_title:
            return None
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT {_SONG_SELECT_COLS}
                FROM allsongs
                WHERE LOWER(TRIM(COALESCE(artist_name, ''))) = ?
                  AND LOWER(TRIM(COALESCE(song_name, ''))) = ?
                LIMIT 1
                """,
                (norm_artist, norm_title),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return SongRecord(*row)

    def update_artist_and_song(
        self, file_directory: str, artist_name: str, song_name: str
    ) -> None:
        """Update extracted artist and song title metadata for a file path."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE allsongs
                SET artist_name = ?, song_name = ?
                WHERE file_directory = ?
                """,
                (artist_name, song_name, file_directory),
            )
            conn.commit()

    def update_lyrics(
        self,
        file_directory: str,
        lyrics: str,
        *,
        artist_name: str | None = None,
        song_name: str | None = None,
    ) -> None:
        """Persist fetched lyrics (and optional metadata) and clear ``error``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            if artist_name is not None and song_name is not None:
                cursor.execute(
                    """
                    UPDATE allsongs
                    SET lyrics = ?, artist_name = ?, song_name = ?, error = 0
                    WHERE file_directory = ?
                    """,
                    (lyrics, artist_name, song_name, file_directory),
                )
            else:
                cursor.execute(
                    """
                    UPDATE allsongs
                    SET lyrics = ?, error = 0
                    WHERE file_directory = ?
                    """,
                    (lyrics, file_directory),
                )
            conn.commit()

    def mark_lyrics_error(self, file_directory: str, error_code: int = 1) -> None:
        """Mark ``allsongs.error`` for a failed lyrics lookup."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE allsongs
                SET error = ?
                WHERE file_directory = ?
                """,
                (error_code, file_directory),
            )
            conn.commit()

    def reset_failed_lyrics_flags(self) -> int:
        """Reset ``error = NULL`` for failed lookups so the worker retries them."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE allsongs
                SET error = NULL
                WHERE error = 1 AND (lyrics IS NULL OR lyrics = '')
                """
            )
            updated = cursor.rowcount
            conn.commit()
        return updated

    def get_lyrics(self, file_directory: str) -> str | None:
        """Fetch stored lyrics for ``file_directory``, or ``None`` if absent."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT lyrics FROM allsongs
                WHERE file_directory = ?
                """,
                (file_directory,),
            )
            row = cursor.fetchone()

        if row and row[0]:
            return row[0]
        return None

    def get_lyrics_status_counts(self) -> dict[str, int]:
        """Return counts of total, cached, pending, and failed lyrics entries."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN lyrics IS NOT NULL AND lyrics != '' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN (lyrics IS NULL OR lyrics = '') AND error IS NULL THEN 1 ELSE 0 END),
                    SUM(CASE WHEN (lyrics IS NULL OR lyrics = '') AND error = 1 THEN 1 ELSE 0 END)
                FROM allsongs
                """
            )
            total, cached, pending, failed = cursor.fetchone()
        return {
            "total": total or 0,
            "cached": cached or 0,
            "pending": pending or 0,
            "failed": failed or 0,
        }

    def get_pending_lyrics_songs(self, limit: int = 50) -> list[SongRecord]:
        """Return songs missing lyrics that have not failed yet."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT {_SONG_SELECT_COLS}
                FROM allsongs
                WHERE (lyrics IS NULL OR lyrics = '') AND error IS NULL
                ORDER BY song_id ASC
                LIMIT ?
                """,
                (limit,),
            )
            return [SongRecord(*row) for row in cursor.fetchall()]

    def find_song_id_from_name(self, file_directory: str) -> str | None:
        """Look up ``song_id`` string by exact ``file_directory``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT song_id FROM allsongs
                WHERE file_directory = ?
                """,
                (file_directory,),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return str(row[0])

    def find_download_link_from_pk(self, song_pk: str) -> str | None:
        """Look up ``downloaded_from`` URL string by ``song_id``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT downloaded_from FROM allsongs
                WHERE song_id = ?
                """,
                (song_pk,),
            )
            row = cursor.fetchone()
        if row is None or row[0] is None:
            return None
        return str(row[0])

    def get_song_record(self, file_directory: str) -> SongRecord | None:
        """Return full metadata for a song by ``file_directory``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT {_SONG_SELECT_COLS}
                FROM allsongs
                WHERE file_directory = ?
                """,
                (file_directory,),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return SongRecord(*row)

    def get_songs_by_paths(
        self, file_directories: list[str]
    ) -> list[SongRecord]:
        """Return ``SongRecord`` items matching ``file_directories`` in order."""
        if not file_directories:
            return []
        placeholders = ",".join("?" for _ in file_directories)
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT {_SONG_SELECT_COLS}
                FROM allsongs
                WHERE file_directory IN ({placeholders})
                """,
                file_directories,
            )
            by_path = {
                row[1]: SongRecord(*row) for row in cursor.fetchall()
            }
        return [by_path[path] for path in file_directories if path in by_path]

    def list_all_songs(self) -> list[SongRecord]:
        """Return all rows from ``allsongs``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT {_SONG_SELECT_COLS}
                FROM allsongs
                """
            )
            return [SongRecord(*row) for row in cursor.fetchall()]

    def get_metadata_map_for_paths(
        self, file_directories: list[str]
    ) -> dict[str, tuple[str | None, str | None]]:
        """Return ``{file_directory: (artist_name, song_name)}`` for search."""
        if not file_directories:
            return {}
        placeholders = ",".join("?" for _ in file_directories)
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT file_directory, artist_name, song_name
                FROM allsongs
                WHERE file_directory IN ({placeholders})
                """,
                file_directories,
            )
            return {row[0]: (row[1], row[2]) for row in cursor.fetchall()}

    def get_global_play_seq(self) -> int:
        """Return the persistent monotonic song-event sequence counter."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT value FROM app_state WHERE key = 'global_play_seq'"
            )
            row = cursor.fetchone()
        if row is None:
            return 0
        return int(row[0])

    def advance_global_play_seq(self, delta: int = 1) -> int:
        """Increment and return the persistent ``global_play_seq`` counter."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT value FROM app_state WHERE key = 'global_play_seq'"
            )
            row = cursor.fetchone()
            new_val = (int(row[0]) if row else 0) + delta
            cursor.execute(
                """
                INSERT INTO app_state (key, value)
                VALUES ('global_play_seq', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (str(new_val),),
            )
            conn.commit()
        return new_val

    def increment_listened(
        self,
        file_directory: str,
        timestamp: str | None = None,
        *,
        reset_skip_streak: bool = True,
    ) -> None:
        """Increment ``times_listened``, stamp UTC time, and optionally reset skip streak."""
        stamped_at = timestamp or utc_now_str()
        streak_sql = ", consecutive_skips = 0" if reset_skip_streak else ""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                UPDATE allsongs
                SET times_listened = COALESCE(times_listened, 0) + 1,
                    last_listened_to = ?
                    {streak_sql}
                WHERE file_directory = ?
                """,
                (stamped_at, file_directory),
            )
            conn.commit()

    def increment_skipped(self, file_directory: str) -> None:
        """Increment ``times_skipped`` for ``file_directory``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE allsongs
                SET times_skipped = COALESCE(times_skipped, 0) + 1
                WHERE file_directory = ?
                """,
                (file_directory,),
            )
            conn.commit()

    def record_skip(
        self,
        file_directory: str,
        skip_type: str,
        *,
        random_skip_tiers: tuple[int, ...] = (15, 30, 45, 100),
        triggers_cooldown: bool = True,
        current_seq: int | None = None,
    ) -> None:
        """Record a categorized skip and escalate consecutive skip cooldown if enabled."""
        col_name = _SKIP_COLUMN_MAP.get(skip_type)
        with self.db.connect() as conn:
            cursor = conn.cursor()
            if col_name:
                cursor.execute(
                    f"""
                    UPDATE allsongs
                    SET times_skipped = COALESCE(times_skipped, 0) + 1,
                        {col_name} = COALESCE({col_name}, 0) + 1
                    WHERE file_directory = ?
                    """,
                    (file_directory,),
                )
            else:
                cursor.execute(
                    """
                    UPDATE allsongs
                    SET times_skipped = COALESCE(times_skipped, 0) + 1
                    WHERE file_directory = ?
                    """,
                    (file_directory,),
                )

            if triggers_cooldown and random_skip_tiers:
                cursor.execute(
                    """
                    SELECT COALESCE(consecutive_skips, 0),
                           COALESCE(random_cooldown_until, 0)
                    FROM allsongs
                    WHERE file_directory = ?
                    """,
                    (file_directory,),
                )
                row = cursor.fetchone()
                if row is not None:
                    old_streak, old_until = int(row[0]), int(row[1])
                    new_streak = old_streak + 1
                    tier_idx = min(new_streak - 1, len(random_skip_tiers) - 1)
                    cooldown_len = random_skip_tiers[tier_idx]
                    seq_base = (
                        current_seq
                        if current_seq is not None
                        else self.get_global_play_seq()
                    )
                    new_until = max(old_until, seq_base + cooldown_len)
                    cursor.execute(
                        """
                        UPDATE allsongs
                        SET consecutive_skips = ?,
                            random_cooldown_until = ?
                        WHERE file_directory = ?
                        """,
                        (new_streak, new_until, file_directory),
                    )
            conn.commit()

    def set_point_cooldown(
        self, file_directories: list[str], until_seq: int
    ) -> None:
        """Mark ``point_cooldown_until`` for songs chosen by the point system."""
        if not file_directories:
            return
        placeholders = ",".join("?" for _ in file_directories)
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                UPDATE allsongs
                SET point_cooldown_until = MAX(COALESCE(point_cooldown_until, 0), ?)
                WHERE file_directory IN ({placeholders})
                """,
                [until_seq, *file_directories],
            )
            conn.commit()

    def get_top_songs(
        self, order_by: str = "times_listened", limit: int = 5
    ) -> list[SongRecord]:
        """Return top songs ordered by a safe allowlisted metric column."""
        allowed = {
            "times_listened": "COALESCE(times_listened, 0) DESC, song_id ASC",
            "times_skipped": "COALESCE(times_skipped, 0) DESC, song_id ASC",
            "last_listened_to": "last_listened_to DESC, song_id ASC",
        }
        order_clause = allowed.get(order_by, allowed["times_listened"])
        where_clause = (
            "WHERE last_listened_to IS NOT NULL AND last_listened_to != ''"
            if order_by == "last_listened_to"
            else ""
        )
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT {_SONG_SELECT_COLS}
                FROM allsongs
                {where_clause}
                ORDER BY {order_clause}
                LIMIT ?
                """,
                (limit,),
            )
            return [SongRecord(*row) for row in cursor.fetchall()]
