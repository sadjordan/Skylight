"""Application configuration and mutable playback state for Skylight."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AppConfig:
    """Static configuration values for the Skylight application."""

    default_directory: str = "music"
    default_playlist: str = "default"
    search_engine: str = "https://duckduckgo.com/html/?q="
    db_file: str = "songs.db"
    fuzzy_threshold: int = 60


@dataclass
class PlayerState:
    """Mutable runtime state for the active playback session."""

    debug: bool = False
    playlist: str = "default"
    reload: bool = False
    paused: bool = False
    num_songs: int = 0
    count: int = 0
    song_dict: dict[int, tuple[str, str]] = field(default_factory=dict)
    repeat: bool = False

    def reset(self) -> None:
        """Reset transient playback state when reloading or switching playlists."""
        self.num_songs = 0
        self.count = 0
        self.paused = False
        self.reload = False
        self.song_dict = {}
        self.repeat = False

    def bounds_check(self) -> None:
        """Wrap the current song index back within the queue bounds."""
        if self.num_songs > 0 and self.count >= self.num_songs:
            self.count = self.count % self.num_songs

    def current_song(self) -> tuple[str, str]:
        """Return the ``(filename, filepath)`` tuple for the active queue index."""
        return self.song_dict[self.count]

