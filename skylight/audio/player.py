"""Pygame-backed audio player, dynamic 4+1 queue controller, and skip telemetry."""

from __future__ import annotations

import asyncio
import random

import pygame

from skylight.config import AppConfig, PlayerState, SmartQueueConfig
from skylight.db.database import utc_days_ago_str
from skylight.db.log_repository import LogRepository
from skylight.db.playlist_repository import PlaylistRepository
from skylight.db.song_repository import SongRepository
from skylight.services.search import search_song, song_from_index
from skylight.services.smart_queue import SmartQueueEngine

_ENTRY_TO_EVENT_TYPE = {
    "auto": "listen",
    "skipped_to": "skipped_to_listen",
    "play_cmd": "play_cmd_listen",
    "replay": "replay_listen",
}


class MusicPlayer:
    """Controls ``pygame.mixer`` playback, smart/static queues, and telemetry."""

    def __init__(
        self,
        config: AppConfig,
        state: PlayerState,
        song_repo: SongRepository,
        playlist_repo: PlaylistRepository,
        log_repo: LogRepository | None = None,
        smart_queue_config: SmartQueueConfig | None = None,
        smart_queue_engine: SmartQueueEngine | None = None,
    ) -> None:
        self.config = config
        self.state = state
        self.song_repo = song_repo
        self.playlist_repo = playlist_repo
        self.log_repo = log_repo
        self.smart_queue_config = smart_queue_config or SmartQueueConfig()
        self.smart_queue_engine = smart_queue_engine or SmartQueueEngine(
            self.smart_queue_config
        )
        self._skip_requested: bool = False
        self._pending_entry_source: str = "auto"

    async def play_song(self, song_path: str) -> None:
        """Load and start playing an audio file via ``pygame.mixer``."""
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, pygame.mixer.init)
            await loop.run_in_executor(None, pygame.mixer.music.load, song_path)
            await loop.run_in_executor(None, pygame.mixer.music.play)
        except Exception as exc:
            print(f"Error playing audio: {exc}")

    def _display_name_for_path(self, song_dir: str) -> str:
        prefix = self.config.default_directory + "/"
        if song_dir.startswith(prefix):
            return song_dir[len(prefix) :].strip()
        return song_dir.strip()

    def _populate_dynamic_queue(
        self, *, exclude_paths: set[str] | None = None
    ) -> None:
        """Build a fresh smart queue (up to 5 songs) and persist point cooldowns."""
        all_paths = [
            self.state.playlist_songs[i][1]
            for i in range(self.state.playlist_num_songs)
        ]
        songs = self.song_repo.get_songs_by_paths(all_paths)
        since_utc = utc_days_ago_str(self.smart_queue_config.window_days)
        events = (
            self.log_repo.get_events_since(since_utc)
            if self.log_repo is not None
            else []
        )
        current_seq = self.song_repo.get_global_play_seq()

        selections = self.smart_queue_engine.generate_queue(
            songs,
            events,
            current_seq,
            exclude_paths=exclude_paths,
        )

        self.state.song_dict = {}
        self.state.queue_sources = {}
        for idx, sel in enumerate(selections):
            self.state.song_dict[idx] = (
                self._display_name_for_path(sel.song.file_directory),
                sel.song.file_directory,
            )
            self.state.queue_sources[idx] = sel.source
        self.state.num_songs = len(selections)
        self.state.count = 0

        point_paths = [
            sel.song.file_directory
            for sel in selections
            if sel.source == "point_system"
        ]
        if point_paths:
            cd_len = self.smart_queue_config.cooldowns.point_system_songs
            if self.smart_queue_config.cooldowns.clamp_cooldown_to_playlist:
                max_cd = max(
                    0, len(songs) - self.smart_queue_config.queue_size
                )
                cd_len = min(cd_len, max_cd)
            if cd_len > 0:
                self.song_repo.set_point_cooldown(
                    point_paths, current_seq + cd_len
                )

    def _print_current_queue(self, header: str = "Queue:") -> None:
        print(header)
        if self.state.num_songs == 0:
            print("    (empty playlist)")
        else:
            for song_num in range(1, self.state.num_songs + 1):
                name = self.state.song_dict[song_num - 1][0]
                if self.state.debug and (song_num - 1) in self.state.queue_sources:
                    src = self.state.queue_sources[song_num - 1]
                    print(f"    {song_num}. {name} [{src}]")
                else:
                    print(f"    {song_num}. {name}")
        print()

    def load_playlist_queue(self) -> None:
        """Sync ``music/``, load playlist/album songs, and initialize queue."""
        self.song_repo.sync_directory(self.config.default_directory)
        self.playlist_repo.record_playlist_switch(
            self.state.playlist, playlist_type=self.state.playlist_type
        )
        file_dirs = self.playlist_repo.get_playlist_song_paths(
            self.state.playlist, playlist_type=self.state.playlist_type
        )

        self.state.playlist_songs = {}
        for idx, song_dir in enumerate(file_dirs):
            self.state.playlist_songs[idx] = (
                self._display_name_for_path(song_dir),
                song_dir,
            )
        self.state.playlist_num_songs = len(file_dirs)
        self.state.smart_queue_active = (
            self.playlist_repo.is_smart_queue_enabled(
                self.state.playlist, playlist_type=self.state.playlist_type
            )
        )
        self.state.entry_source = "auto"

        if self.state.smart_queue_active:
            self._populate_dynamic_queue()
            self._print_current_queue("Smart Queue:")
        else:
            self.state.song_dict = dict(self.state.playlist_songs)
            self.state.queue_sources = {}
            self.state.num_songs = self.state.playlist_num_songs
            self.state.count = 0
            header = (
                f"Album ({self.state.playlist}):"
                if self.state.playlist_type == "album"
                else "Queue:"
            )
            self._print_current_queue(header)

    async def run_loop(self) -> None:
        """Run the main async playback loop until reload is triggered."""
        self.load_playlist_queue()

        while self.state.num_songs == 0:
            if self.state.reload:
                self.state.reset()
                return
            await asyncio.sleep(0.2)

        last_played_path: str | None = None
        while True:
            if self.state.debug:
                print(self.state.num_songs)

            if self.state.smart_queue_active:
                if self.state.count >= self.state.num_songs:
                    exclude = (
                        {last_played_path} if last_played_path else None
                    )
                    self._populate_dynamic_queue(exclude_paths=exclude)
                    self._print_current_queue("New Smart Queue:")
            else:
                self.state.bounds_check()

            current_name, current_path = self.state.song_dict[self.state.count]
            last_played_path = current_path
            self._skip_requested = False
            self._pending_entry_source = "auto"

            self.song_repo.advance_global_play_seq(1)
            if (
                not self.state.history
                or self.state.history[-1][1] != current_path
            ):
                self.state.history.append((current_name, current_path))
                if len(self.state.history) > 50:
                    self.state.history.pop(0)

            print("Now playing: " + current_name)
            await self.play_song(current_path)
            if self.state.debug:
                print("count is: " + str(self.state.count))

            while True:
                if self.state.paused:
                    await asyncio.sleep(0.2)
                elif pygame.mixer.music.get_busy():
                    await asyncio.sleep(0.2)
                elif self.state.reload:
                    self.state.reset()
                    return
                elif self.state.repeat:
                    if not self._skip_requested:
                        self._record_completed_listen(current_path)
                    break
                else:
                    if not self._skip_requested:
                        self._record_completed_listen(current_path)
                    self.state.count += 1
                    self.state.entry_source = self._pending_entry_source
                    break

    def _record_completed_listen(self, song_path: str) -> None:
        """Record a completed listen in counters and ``listening_log``."""
        event_type = _ENTRY_TO_EVENT_TYPE.get(
            self.state.entry_source, "listen"
        )
        reset_streak = (
            self.smart_queue_config.cooldowns.reset_skip_streak_on_listen
        )
        self.song_repo.increment_listened(
            song_path, reset_skip_streak=reset_streak
        )
        self.playlist_repo.increment_playlist_songs_listened(
            self.state.playlist, playlist_type=self.state.playlist_type
        )
        if self.log_repo is not None:
            rec = self.song_repo.get_song_record(song_path)
            artist_name = rec.artist_name if rec else None
            self.log_repo.log_listen(
                song_path,
                event_type=event_type,
                artist_name=artist_name,
            )

    def _record_skip(self, skip_type: str) -> None:
        """Record a categorized skip on ``allsongs`` and in ``listening_log``."""
        if not (0 <= self.state.count < self.state.num_songs):
            return
        current_path = self.state.song_dict[self.state.count][1]
        cd_cfg = self.smart_queue_config.cooldowns
        triggers = skip_type in cd_cfg.skip_triggers_random_cooldown

        tiers = cd_cfg.random_skip_tiers
        if cd_cfg.clamp_cooldown_to_playlist and self.state.playlist_num_songs > 0:
            max_cd = max(
                0,
                self.state.playlist_num_songs
                - self.smart_queue_config.queue_size,
            )
            tiers = tuple(min(t, max_cd) for t in tiers)

        self.song_repo.record_skip(
            current_path,
            skip_type,
            random_skip_tiers=tiers,
            triggers_cooldown=triggers,
        )
        if self.log_repo is not None:
            rec = self.song_repo.get_song_record(current_path)
            artist_name = rec.artist_name if rec else None
            self.log_repo.log_listen(
                current_path,
                event_type=skip_type,
                artist_name=artist_name,
            )

    def record_playlist_switch_skip(self) -> None:
        """Record ``skip_playlist_switch`` when switching away from a playing song."""
        self._record_skip("skip_playlist_switch")

    def toggle_pause(self) -> None:
        """Pause or unpause the currently playing track."""
        if not self.state.paused:
            pygame.mixer.music.pause()
            self.state.paused = True
        else:
            pygame.mixer.music.unpause()
            self.state.paused = False

    def skip_next(self) -> None:
        """Stop the current track, record ``skip_next``, and advance."""
        self._skip_requested = True
        self._pending_entry_source = "skipped_to"
        self._record_skip("skip_next")
        pygame.mixer.music.stop()
        self.state.paused = False

    def skip_previous(self) -> None:
        """Stop the current track and replay the previous song."""
        if self.state.num_songs == 0:
            return
        self._skip_requested = True
        self._pending_entry_source = "replay"
        pygame.mixer.music.stop()
        self.state.paused = False

        if self.state.smart_queue_active:
            if len(self.state.history) >= 2:
                self.state.history.pop()  # remove current
                prev_entry = self.state.history.pop()
                target_slot = max(0, self.state.count)
                self.state.song_dict[target_slot] = prev_entry
                self.state.count = target_slot - 1
            else:
                self.state.count -= 1
            return

        if self.state.debug:
            print("count within j after stop(): " + str(self.state.count))
        if self.state.count == 0:
            self.state.count = self.state.num_songs
        self.state.count -= 2
        self.state.bounds_check()

    def random_skip(self) -> None:
        """Jump forward by a random offset within the queue."""
        if self.state.num_songs == 0:
            return
        self._skip_requested = True
        self._pending_entry_source = "skipped_to"
        self._record_skip("skip_next")
        r_num = random.randint(0, self.state.num_songs)
        for _ in range(r_num):
            pygame.mixer.music.stop()
        self.state.count += r_num
        if not self.state.smart_queue_active:
            self.state.bounds_check()

    def toggle_repeat(self) -> None:
        """Toggle single-track repeat mode."""
        self.state.repeat = not self.state.repeat
        if self.state.repeat:
            print("Repeating Current Song")
        else:
            print("Repeat Disabled")

    def print_next_song(self) -> None:
        """Print the song scheduled immediately after the current track."""
        if self.state.num_songs == 0:
            print("Queue is empty.")
            return
        if self.state.smart_queue_active:
            if self.state.count + 1 < self.state.num_songs:
                print(
                    "Playing next: "
                    + self.state.song_dict[self.state.count + 1][0]
                )
            else:
                print("End of current 5-song queue (next batch will generate).")
            return

        self.state.bounds_check()
        count = self.state.count
        if count == self.state.num_songs - 1:
            count = -1
            if self.state.debug:
                print(count)
        print("Playing next: " + self.state.song_dict[count + 1][0])

    def print_previous_song(self) -> None:
        """Print the song immediately before the current track."""
        if self.state.num_songs == 0:
            print("Queue is empty.")
            return
        if self.state.smart_queue_active:
            if len(self.state.history) >= 2:
                print("Played previously: " + self.state.history[-2][0])
            else:
                print("No previously played song yet.")
            return

        self.state.bounds_check()
        if self.state.count == -1:
            print("You just shuffled the playlist, unable to display previous song")
            return
        count = self.state.count
        if self.state.debug:
            print(count)
        if count == 0:
            count = self.state.num_songs
            if self.state.debug:
                print(count)
        print("Played previously: " + self.state.song_dict[count - 1][0])

    def print_now_playing(self) -> None:
        """Print the currently playing track."""
        if self.state.num_songs == 0:
            print("Queue is empty.")
            return
        if self.state.count < 0 or self.state.count >= self.state.num_songs:
            print("You just shuffled the playlist, unable to display current song")
            return
        print("Playing now: " + self.state.song_dict[self.state.count][0])

    def print_queue(self) -> None:
        """Print the current track followed by the upcoming queue."""
        if self.state.num_songs == 0:
            print("Queue is empty.")
            return
        queue_count = self.state.count
        print(f"    Playing now: {self.state.song_dict[self.state.count][0]}")
        if self.state.smart_queue_active:
            for offset, idx in enumerate(
                range(queue_count + 1, self.state.num_songs), start=1
            ):
                print(f"    {offset}. {self.state.song_dict[idx][0]}")
            return

        queue_count += 1
        for i in range(1, self.state.num_songs):
            if queue_count >= self.state.num_songs:
                queue_count = queue_count - self.state.num_songs
            print(f"    {i}. {self.state.song_dict[queue_count][0]}")
            queue_count += 1

    def shuffle_queue(self) -> None:
        """Shuffle the queue (or regenerate a fresh smart queue in smart mode)."""
        if self.state.smart_queue_active:
            if self.state.playlist_num_songs <= 1:
                print("Not enough songs to shuffle.")
                return
            current_path = (
                self.state.song_dict[self.state.count][1]
                if 0 <= self.state.count < self.state.num_songs
                else None
            )
            self._skip_requested = True
            self._pending_entry_source = "auto"
            self._record_skip("skip_shuffle")
            self._populate_dynamic_queue(
                exclude_paths={current_path} if current_path else None
            )
            self._print_current_queue("New Smart Queue:")
            self.state.count = -1
            pygame.mixer.music.stop()
            return

        if self.state.num_songs <= 1:
            print("Not enough songs to shuffle.")
            return
        self.state.bounds_check()
        song_list = list(self.state.song_dict.values())
        if self.state.debug:
            print("song_list length: " + str(len(song_list)))
        random.shuffle(song_list)
        if self.state.debug:
            print(self.state.num_songs)
            print(len([0, 1]))
        for i in range(self.state.num_songs):
            if self.state.debug:
                print("shuffle i = " + str(i))
            self.state.song_dict[i] = song_list[i]

        queue_count = 1
        print("New Shuffled Queue")
        print(f"    Playing next: {self.state.song_dict[queue_count][0]}")
        queue_count += 1
        for i in range(1, self.state.num_songs):
            if queue_count >= self.state.num_songs:
                queue_count = queue_count - self.state.num_songs
            print(f"    {i + 1}. {self.state.song_dict[queue_count][0]}")
            queue_count += 1
        self.state.count = 0

    def queue_metadata_map(self) -> dict[str, tuple[str | None, str | None]]:
        """Return ``artist/song`` metadata for all tracks in the active playlist."""
        if self.state.playlist_songs:
            paths = [
                self.state.playlist_songs[i][1]
                for i in range(self.state.playlist_num_songs)
            ]
        else:
            paths = [
                self.state.song_dict[i][1] for i in range(self.state.num_songs)
            ]
        return self.song_repo.get_metadata_map_for_paths(paths)

    def play_by_query(self, song_query: str) -> None:
        """Jump to a song by queue number or fuzzy title/metadata match."""
        if self.state.num_songs == 0:
            print("Queue is empty.")
            return

        stripped = song_query.strip()
        if stripped.isdigit() and int(stripped) <= self.state.num_songs:
            match_idx = song_from_index(
                song_query, self.state, output="index"
            )
            assert isinstance(match_idx, int)
            self._skip_requested = True
            self._pending_entry_source = "play_cmd"
            self._record_skip("skip_play_other")
            self.state.count = match_idx - 1
            pygame.mixer.music.stop()
            return

        match = search_song(
            song_query,
            self.state,
            threshold=self.config.fuzzy_threshold,
            metadata_map=self.queue_metadata_map(),
        )
        if not match:
            print("Unable to find song")
            return

        self._skip_requested = True
        self._pending_entry_source = "play_cmd"
        self._record_skip("skip_play_other")

        for i in range(self.state.num_songs):
            if self.state.song_dict[i][0] == match:
                self.state.count = i - 1
                pygame.mixer.music.stop()
                return

        # Match exists in the full playlist outside the current 5-song smart queue
        for i in range(self.state.playlist_num_songs):
            if self.state.playlist_songs[i][0] == match:
                insert_idx = max(0, self.state.count + 1)
                for shift_idx in range(self.state.num_songs, insert_idx, -1):
                    self.state.song_dict[shift_idx] = self.state.song_dict[
                        shift_idx - 1
                    ]
                    if (shift_idx - 1) in self.state.queue_sources:
                        self.state.queue_sources[shift_idx] = (
                            self.state.queue_sources[shift_idx - 1]
                        )
                self.state.song_dict[insert_idx] = self.state.playlist_songs[i]
                self.state.queue_sources[insert_idx] = "play_cmd"
                self.state.num_songs += 1
                self.state.count = insert_idx - 1
                pygame.mixer.music.stop()
                return

    def request_reload(self) -> None:
        """Stop playback and flag the player loop to reload."""
        self._skip_requested = True
        self.state.reload = True
        self.state.repeat = False
        pygame.mixer.music.stop()

    def stop_music(self) -> None:
        """Stop active ``pygame.mixer`` playback."""
        pygame.mixer.music.stop()
