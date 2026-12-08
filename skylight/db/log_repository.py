"""Repository for ``listening_log`` (playback events) and ``audit_log`` tables."""

from __future__ import annotations

from dataclasses import dataclass

from skylight.db.database import Database, utc_now_str

LISTEN_EVENT_TYPES = (
    "listen",
    "skipped_to_listen",
    "play_cmd_listen",
    "replay_listen",
    "legacy_listen",
)


@dataclass(frozen=True)
class ListeningLogEntry:
    """Single playback event entry stored in ``listening_log``."""

    log_id: int
    song: str
    date_time: str
    event_type: str = "legacy_listen"
    artist_name: str | None = None


@dataclass(frozen=True)
class AuditLogEntry:
    """Single CLI command audit log entry."""

    log_id: int
    action: str
    date_time: str


class LogRepository:
    """Persists and queries playback events and user command audit logs."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def log_listen(
        self,
        song: str,
        date_time: str | None = None,
        *,
        event_type: str = "listen",
        artist_name: str | None = None,
    ) -> None:
        """Record a playback event (listen or skip_*) in ``listening_log`` (UTC)."""
        stamped_at = date_time or utc_now_str()
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO listening_log (song, date_time, event_type, artist_name)
                VALUES (?, ?, ?, ?)
                """,
                (song, stamped_at, event_type, artist_name),
            )
            conn.commit()

    def log_action(
        self, action: str, date_time: str | None = None
    ) -> None:
        """Record a CLI command entered by the user in ``audit_log`` (UTC)."""
        stamped_at = date_time or utc_now_str()
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO audit_log (action, date_time)
                VALUES (?, ?)
                """,
                (action, stamped_at),
            )
            conn.commit()

    def get_listening_logs(
        self, limit: int = 20, *, include_skips: bool = False
    ) -> list[ListeningLogEntry]:
        """Return recent rows from ``listening_log`` (listens only by default)."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            if include_skips:
                cursor.execute(
                    """
                    SELECT log_id, song, date_time,
                           COALESCE(event_type, 'legacy_listen'), artist_name
                    FROM listening_log
                    ORDER BY log_id DESC
                    LIMIT ?
                    """,
                    (limit,),
                )
            else:
                placeholders = ",".join("?" for _ in LISTEN_EVENT_TYPES)
                cursor.execute(
                    f"""
                    SELECT log_id, song, date_time,
                           COALESCE(event_type, 'legacy_listen'), artist_name
                    FROM listening_log
                    WHERE COALESCE(event_type, 'legacy_listen') IN ({placeholders})
                    ORDER BY log_id DESC
                    LIMIT ?
                    """,
                    [*LISTEN_EVENT_TYPES, limit],
                )
            return [ListeningLogEntry(*row) for row in cursor.fetchall()]

    def get_events_since(self, since_utc: str) -> list[ListeningLogEntry]:
        """Return all ``listening_log`` events with ``date_time >= since_utc``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT log_id, song, date_time,
                       COALESCE(event_type, 'legacy_listen'), artist_name
                FROM listening_log
                WHERE date_time >= ?
                ORDER BY log_id ASC
                """,
                (since_utc,),
            )
            return [ListeningLogEntry(*row) for row in cursor.fetchall()]

    def get_audit_logs(self, limit: int = 20) -> list[AuditLogEntry]:
        """Return the most recent ``limit`` rows from ``audit_log``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT log_id, action, date_time
                FROM audit_log
                ORDER BY log_id DESC
                LIMIT ?
                """,
                (limit,),
            )
            return [AuditLogEntry(*row) for row in cursor.fetchall()]
