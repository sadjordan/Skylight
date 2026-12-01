"""Background asyncio worker for automated keyless lyrics extraction."""

from __future__ import annotations

import asyncio

from skylight.config import PlayerState
from skylight.db.song_repository import SongRepository
from skylight.services.lyrics import LyricsService


class LyricsWorker:
    """Periodically backfills missing lyrics in ``allsongs`` without blocking audio."""

    def __init__(
        self,
        state: PlayerState,
        song_repo: SongRepository,
        lyrics_service: LyricsService,
        delay_seconds: float = 3.0,
        idle_seconds: float = 5.0,
        enabled: bool = True,
    ) -> None:
        self.state = state
        self.song_repo = song_repo
        self.lyrics_service = lyrics_service
        self.delay_seconds = delay_seconds
        self.idle_seconds = idle_seconds
        self.enabled = enabled
        self._stop_event = asyncio.Event()

    def pause(self) -> None:
        """Pause background lyrics extraction."""
        self.enabled = False

    def resume(self) -> None:
        """Resume background lyrics extraction."""
        self.enabled = True

    def stop(self) -> None:
        """Signal the background loop to terminate."""
        self._stop_event.set()

    def _pick_next_pending_path(self) -> str | None:
        """Prioritize the current track/queue, then remaining pending songs."""
        if 0 <= self.state.count < self.state.num_songs:
            current_path = self.state.song_dict[self.state.count][1]
            rec = self.song_repo.get_song_record(current_path)
            if rec and not rec.lyrics and rec.error is None:
                return rec.file_directory

        for i in range(self.state.num_songs):
            path = self.state.song_dict[i][1]
            rec = self.song_repo.get_song_record(path)
            if rec and not rec.lyrics and rec.error is None:
                return rec.file_directory

        pending = self.song_repo.get_pending_lyrics_songs(limit=1)
        if pending:
            return pending[0].file_directory
        return None

    async def run_once(self) -> str | None:
        """Attempt lyrics extraction for one pending song, returning its path."""
        target_path = self._pick_next_pending_path()
        if target_path is None:
            return None
        await asyncio.to_thread(
            self.lyrics_service.auto_extract_lyrics_for_song, target_path
        )
        return target_path

    async def run_loop(self) -> None:
        """Continuously process pending lyrics until stopped."""
        while not self._stop_event.is_set():
            wait_time = 1.0
            if self.enabled:
                processed = await self.run_once()
                wait_time = (
                    self.delay_seconds if processed else self.idle_seconds
                )
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(), timeout=wait_time
                )
            except asyncio.TimeoutError:
                pass

