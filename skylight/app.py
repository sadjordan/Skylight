"""Top-level application wiring and asyncio execution loop."""

from __future__ import annotations

import asyncio
import random
import time

from skylight.audio.player import MusicPlayer
from skylight.commands import CommandContext, CommandRegistry, build_default_registry
from skylight.config import AppConfig, PlayerState, load_smart_queue_config
from skylight.db import Database, LogRepository, PlaylistRepository, SongRepository
from skylight.services.album_service import AlbumService
from skylight.services.downloader import YouTubeDownloader
from skylight.services.duplicates import DuplicateDetector
from skylight.services.lyrics import LyricsService
from skylight.services.lyrics_worker import LyricsWorker
from skylight.services.smart_queue import SmartQueueEngine


class SkylightApp:
    """Coordinates database setup, playback, background lyrics, and CLI dispatch."""

    def __init__(
        self,
        config: AppConfig | None = None,
        registry: CommandRegistry | None = None,
    ) -> None:
        self.config = config or AppConfig()
        self.smart_queue_config = load_smart_queue_config(
            self.config.smart_queue_config_file
        )
        self.smart_queue_engine = SmartQueueEngine(self.smart_queue_config)
        self.state = PlayerState(playlist=self.config.default_playlist)
        self.db = Database(self.config.db_file)
        self.song_repo = SongRepository(
            self.db, default_playlist=self.config.default_playlist
        )
        self.playlist_repo = PlaylistRepository(
            self.db, default_playlist=self.config.default_playlist
        )
        self.log_repo = LogRepository(self.db)
        self.player = MusicPlayer(
            config=self.config,
            state=self.state,
            song_repo=self.song_repo,
            playlist_repo=self.playlist_repo,
            log_repo=self.log_repo,
            smart_queue_config=self.smart_queue_config,
            smart_queue_engine=self.smart_queue_engine,
        )
        self.duplicate_detector = DuplicateDetector(self.song_repo)
        self.album_service = AlbumService()
        self.downloader = YouTubeDownloader(
            config=self.config,
            song_repo=self.song_repo,
            duplicate_detector=self.duplicate_detector,
        )
        self.lyrics_service = LyricsService(
            config=self.config, song_repo=self.song_repo
        )
        self.lyrics_worker = LyricsWorker(
            state=self.state,
            song_repo=self.song_repo,
            lyrics_service=self.lyrics_service,
            enabled=True,
        )
        self.registry = registry or build_default_registry()

    def create_context(self) -> CommandContext:
        """Build a fresh ``CommandContext`` for the current session."""
        return CommandContext(
            config=self.config,
            state=self.state,
            db=self.db,
            song_repo=self.song_repo,
            playlist_repo=self.playlist_repo,
            player=self.player,
            downloader=self.downloader,
            lyrics_service=self.lyrics_service,
            registry=self.registry,
            log_repo=self.log_repo,
            lyrics_worker=self.lyrics_worker,
            duplicate_detector=self.duplicate_detector,
            album_service=self.album_service,
        )

    async def user_controls(self) -> None:
        """Read CLI commands from stdin and dispatch via the command registry."""
        ctx = self.create_context()
        loop = asyncio.get_running_loop()
        while True:
            raw_cmd = await loop.run_in_executor(None, input)
            await self.registry.dispatch(raw_cmd, ctx)
            if ctx.should_break_input_loop:
                break

    async def run(self) -> None:
        """Run the persistent player, CLI input, and background lyrics worker."""
        random.seed(time.time())
        self.db.initialize()
        print("Type 'help' or '?' to list all commands.\n")

        worker_task = asyncio.create_task(self.lyrics_worker.run_loop())
        try:
            while True:
                self.playlist_repo.universal_playlist()
                await asyncio.gather(
                    self.player.run_loop(),
                    self.user_controls(),
                )
        finally:
            self.lyrics_worker.stop()
            await asyncio.gather(worker_task, return_exceptions=True)


def main() -> None:
    """Entry point for running the Skylight CLI music player."""
    app = SkylightApp()
    asyncio.run(app.run())
