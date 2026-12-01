"""Repository for ``listening_log`` and ``audit_log`` tables."""

from __future__ import annotations

from dataclasses import dataclass

from skylight.db.database import Database, utc_now_str


@dataclass(frozen=True)
class ListeningLogEntry:
    """Single playback completion log entry."""

    log_id: int
    song: str
    date_time: str


@dataclass(frozen=True)
class AuditLogEntry:
    """Single CLI command audit log entry."""

    log_id: int
    action: str
    date_time: str


class LogRepository:
    """Persists and queries listening history and user command audit logs."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def log_listen(
        self, song: str, date_time: str | None = None
    ) -> None:
        """Record a completed song listen in ``listening_log`` (UTC)."""
        stamped_at = date_time or utc_now_str()
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO listening_log (song, date_time)
                VALUES (?, ?)
                """,
                (song, stamped_at),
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

    def get_listening_logs(self, limit: int = 20) -> list[ListeningLogEntry]:
        """Return the most recent ``limit`` rows from ``listening_log``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT log_id, song, date_time
                FROM listening_log
                ORDER BY log_id DESC
                LIMIT ?
                """,
                (limit,),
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

