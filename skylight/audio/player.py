"""Pygame-backed audio player and playback queue controller."""

from __future__ import annotations

import asyncio
import random

import pygame

from skylight.config import AppConfig, PlayerState
from skylight.db.playlist_repository import PlaylistRepository
from skylight.db.song_repository import SongRepository
from skylight.services.search import search_song, song_from_index


class MusicPlayer:
    """Controls ``pygame.mixer`` playback and manages queue progression."""

    def __init__(
        self,
        config: AppConfig,
        state: PlayerState,
        song_repo: SongRepository,
        playlist_repo: PlaylistRepository,
    ) -> None:
        self.config = config
        self.state = state
        self.song_repo = song_repo
        self.playlist_repo = playlist_repo

    async def play_song(self, song_path: str) -> None:
        """Load and start playing an audio file via ``pygame.mixer``."""
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, pygame.mixer.init)
            await loop.run_in_executor(None, pygame.mixer.music.load, song_path)
            await loop.run_in_executor(None, pygame.mixer.music.play)
        except Exception as exc:
            print(f"Error playing audio: {exc}")

    def load_playlist_queue(self) -> None:
        """Populate ``state.song_dict`` and ``state.num_songs`` from the active playlist."""
        self.song_repo.database_check(
            self.config.default_directory, self.state.num_songs
        )
        file_dirs = self.playlist_repo.get_playlist_song_paths(
            self.state.playlist
        )

        self.state.num_songs = len(file_dirs)
        prefix_len = len(self.config.default_directory + "/")
        for queue_order, song_dir in enumerate(file_dirs):
            self.state.song_dict[queue_order] = (
                song_dir[prefix_len:].strip(),
                song_dir,
            )

        print("Queue: ")
        for song_num in range(1, self.state.num_songs + 1):
            print(f"    {song_num}. {self.state.song_dict[song_num - 1][0]}")
        print()

    async def run_loop(self) -> None:
        """Run the main async playback loop until reload is triggered."""
        self.load_playlist_queue()

        while True:
            if self.state.debug:
                print(self.state.num_songs)
            if self.state.count >= self.state.num_songs:
                self.state.count = self.state.count % self.state.num_songs

            current_name, current_path = self.state.song_dict[self.state.count]
            print("Now playing: " + current_name)
            await self.play_song(current_path)
            if self.state.debug:
                print("count is: " + str(self.state.count))

            while True:
                if self.state.paused:
                    await asyncio.sleep(0.2)
                elif pygame.mixer.music.get_busy():
                    await asyncio.sleep(0.2)
                elif self.state.repeat:
                    break
                elif self.state.reload:
                    self.state.reset()
                    return
                else:
                    self.state.count += 1
                    break

    def toggle_pause(self) -> None:
        """Pause or unpause the currently playing track."""
        if not self.state.paused:
            pygame.mixer.music.pause()
            self.state.paused = True
        else:
            pygame.mixer.music.unpause()
            self.state.paused = False

    def skip_next(self) -> None:
        """Stop the current track to advance to the next song."""
        pygame.mixer.music.stop()
        self.state.paused = False

    def skip_previous(self) -> None:
        """Stop the current track and rewind the queue index to the previous song."""
        pygame.mixer.music.stop()
        if self.state.debug:
            print("count within j after stop(): " + str(self.state.count))
        if self.state.count == 0:
            self.state.paused = False
            self.state.count = self.state.num_songs
        self.state.paused = False
        self.state.count -= 2
        self.state.bounds_check()

    def random_skip(self) -> None:
        """Jump forward by a random offset within the queue."""
        r_num = random.randint(0, self.state.num_songs)
        for _ in range(r_num):
            pygame.mixer.music.stop()
        self.state.count += r_num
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
        self.state.bounds_check()
        count = self.state.count
        if count == self.state.num_songs - 1:
            count = -1
            if self.state.debug:
                print(count)
        print("Playing next: " + self.state.song_dict[count + 1][0])

    def print_previous_song(self) -> None:
        """Print the song immediately before the current track."""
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
        if self.state.count == -1:
            print("You just shuffled the playlist, unable to display previous song")
            return
        print("Playing now: " + self.state.song_dict[self.state.count][0])

    def print_queue(self) -> None:
        """Print the current track followed by the upcoming queue."""
        queue_count = self.state.count
        print(f"    Playing now: {self.state.song_dict[self.state.count][0]}")
        queue_count += 1
        for i in range(1, self.state.num_songs):
            if queue_count >= self.state.num_songs:
                queue_count = queue_count - self.state.num_songs
            print(f"    {i}. {self.state.song_dict[queue_count][0]}")
            queue_count += 1

    def shuffle_queue(self) -> None:
        """Shuffle the queue in place and print the new upcoming order."""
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

    def play_by_query(self, song_query: str) -> None:
        """Jump to a song by 1-based queue number or fuzzy title match."""
        stripped = song_query.strip()
        if stripped.isdigit() and int(stripped) <= self.state.num_songs:
            match_idx = song_from_index(
                song_query, self.state, output="index"
            )
            assert isinstance(match_idx, int)
            self.state.count = match_idx - 1
            pygame.mixer.music.stop()
            return

        match = search_song(
            song_query, self.state, threshold=self.config.fuzzy_threshold
        )
        if match:
            for i in range(self.state.num_songs):
                if self.state.song_dict[i][0] == match:
                    self.state.count = i - 1
                    pygame.mixer.music.stop()
                    break
        else:
            print("Unable to find song")

    def request_reload(self) -> None:
        """Stop playback and flag the player loop to reload."""
        self.state.reload = True
        self.state.repeat = False
        pygame.mixer.music.stop()

    def stop_music(self) -> None:
        """Stop active ``pygame.mixer`` playback."""
        pygame.mixer.music.stop()

