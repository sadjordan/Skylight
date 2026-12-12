"""Application configuration, smart-queue settings, and mutable playback state."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class AppConfig:
    """Static configuration values for the Skylight application."""

    default_directory: str = "music"
    default_playlist: str = "default"
    search_engine: str = "https://duckduckgo.com/html/?q="
    db_file: str = "songs.db"
    fuzzy_threshold: int = 60
    smart_queue_config_file: str = "smart_queue_config.json"


@dataclass(frozen=True)
class SmartQueuePointsConfig:
    """Point weights for events within the rolling point window."""

    listen: float = 1.0
    artist_listen_bonus: float = 1.0
    artist_include_self: bool = True
    artist_bonus_cap: float = 10.0
    skipped_to_and_listened: float = 3.0
    play_command_and_listened: float = 3.0
    replayed_and_listened: float = 5.0
    skip_next: float = 0.0
    skip_shuffle: float = 0.0
    skip_play_other: float = 0.0
    skip_playlist_switch: float = 0.0


@dataclass(frozen=True)
class SmartQueueCooldownConfig:
    """Song-count cooldown settings independent of the 30-day point window."""

    point_system_songs: int = 10
    random_skip_tiers: tuple[int, ...] = (15, 30, 45, 100)
    skip_triggers_random_cooldown: tuple[str, ...] = ("skip_next",)
    skip_cooldown_blocks_point_system: bool = True
    reset_skip_streak_on_listen: bool = True
    clamp_cooldown_to_playlist: bool = True


@dataclass(frozen=True)
class SmartQueueRandomConfig:
    """Eligibility thresholds for the random-selection slot."""

    max_points_threshold: float = 0.0
    percentile: float = 50.0


@dataclass(frozen=True)
class SmartQueueConfig:
    """Dynamic smart-queue configuration persisted in JSON."""

    queue_size: int = 5
    point_system_slots: int = 4
    random_slots: int = 1
    window_days: int = 30
    include_legacy_listens: bool = False
    points: SmartQueuePointsConfig = field(
        default_factory=SmartQueuePointsConfig
    )
    cooldowns: SmartQueueCooldownConfig = field(
        default_factory=SmartQueueCooldownConfig
    )
    random_selection: SmartQueueRandomConfig = field(
        default_factory=SmartQueueRandomConfig
    )

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration to a JSON-compatible dictionary."""
        data = asdict(self)
        data["cooldowns"]["random_skip_tiers"] = list(
            self.cooldowns.random_skip_tiers
        )
        data["cooldowns"]["skip_triggers_random_cooldown"] = list(
            self.cooldowns.skip_triggers_random_cooldown
        )
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SmartQueueConfig:
        """Build a validated ``SmartQueueConfig`` merging missing keys with defaults."""
        defaults = cls()
        raw_pts = raw.get("points") or {}
        raw_cd = raw.get("cooldowns") or {}
        raw_rnd = raw.get("random_selection") or {}

        points = SmartQueuePointsConfig(
            listen=float(raw_pts.get("listen", defaults.points.listen)),
            artist_listen_bonus=float(
                raw_pts.get(
                    "artist_listen_bonus", defaults.points.artist_listen_bonus
                )
            ),
            artist_include_self=bool(
                raw_pts.get(
                    "artist_include_self", defaults.points.artist_include_self
                )
            ),
            artist_bonus_cap=max(
                0.0,
                float(
                    raw_pts.get(
                        "artist_bonus_cap", defaults.points.artist_bonus_cap
                    )
                ),
            ),
            skipped_to_and_listened=float(
                raw_pts.get(
                    "skipped_to_and_listened",
                    defaults.points.skipped_to_and_listened,
                )
            ),
            play_command_and_listened=float(
                raw_pts.get(
                    "play_command_and_listened",
                    defaults.points.play_command_and_listened,
                )
            ),
            replayed_and_listened=float(
                raw_pts.get(
                    "replayed_and_listened",
                    defaults.points.replayed_and_listened,
                )
            ),
            skip_next=float(
                raw_pts.get("skip_next", defaults.points.skip_next)
            ),
            skip_shuffle=float(
                raw_pts.get("skip_shuffle", defaults.points.skip_shuffle)
            ),
            skip_play_other=float(
                raw_pts.get("skip_play_other", defaults.points.skip_play_other)
            ),
            skip_playlist_switch=float(
                raw_pts.get(
                    "skip_playlist_switch",
                    defaults.points.skip_playlist_switch,
                )
            ),
        )

        tiers_raw = raw_cd.get(
            "random_skip_tiers", defaults.cooldowns.random_skip_tiers
        )
        tiers = tuple(max(0, int(v)) for v in tiers_raw) or (15, 30, 45, 100)
        triggers_raw = raw_cd.get(
            "skip_triggers_random_cooldown",
            defaults.cooldowns.skip_triggers_random_cooldown,
        )
        triggers = tuple(str(v) for v in triggers_raw)

        cooldowns = SmartQueueCooldownConfig(
            point_system_songs=max(
                0,
                int(
                    raw_cd.get(
                        "point_system_songs",
                        defaults.cooldowns.point_system_songs,
                    )
                ),
            ),
            random_skip_tiers=tiers,
            skip_triggers_random_cooldown=triggers,
            skip_cooldown_blocks_point_system=bool(
                raw_cd.get(
                    "skip_cooldown_blocks_point_system",
                    defaults.cooldowns.skip_cooldown_blocks_point_system,
                )
            ),
            reset_skip_streak_on_listen=bool(
                raw_cd.get(
                    "reset_skip_streak_on_listen",
                    defaults.cooldowns.reset_skip_streak_on_listen,
                )
            ),
            clamp_cooldown_to_playlist=bool(
                raw_cd.get(
                    "clamp_cooldown_to_playlist",
                    defaults.cooldowns.clamp_cooldown_to_playlist,
                )
            ),
        )

        random_selection = SmartQueueRandomConfig(
            max_points_threshold=float(
                raw_rnd.get(
                    "max_points_threshold",
                    defaults.random_selection.max_points_threshold,
                )
            ),
            percentile=min(
                100.0,
                max(
                    0.0,
                    float(
                        raw_rnd.get(
                            "percentile", defaults.random_selection.percentile
                        )
                    ),
                ),
            ),
        )

        queue_size = max(1, int(raw.get("queue_size", defaults.queue_size)))
        point_slots = max(
            0, int(raw.get("point_system_slots", defaults.point_system_slots))
        )
        random_slots = max(
            0, int(raw.get("random_slots", defaults.random_slots))
        )
        if point_slots + random_slots == 0:
            point_slots = queue_size

        return cls(
            queue_size=queue_size,
            point_system_slots=point_slots,
            random_slots=random_slots,
            window_days=max(
                1, int(raw.get("window_days", defaults.window_days))
            ),
            include_legacy_listens=bool(
                raw.get(
                    "include_legacy_listens", defaults.include_legacy_listens
                )
            ),
            points=points,
            cooldowns=cooldowns,
            random_selection=random_selection,
        )


def load_smart_queue_config(path: str | Path) -> SmartQueueConfig:
    """Load ``SmartQueueConfig`` from JSON, creating defaults if missing."""
    config_path = Path(path)
    if not config_path.exists():
        cfg = SmartQueueConfig()
        config_path.write_text(
            json.dumps(cfg.to_dict(), indent=2) + "\n", encoding="utf-8"
        )
        return cfg

    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Smart queue JSON root must be an object.")
        return SmartQueueConfig.from_dict(raw)
    except Exception as exc:
        print(
            f"Warning: Failed to parse {config_path} ({exc}); using defaults."
        )
        return SmartQueueConfig()


@dataclass
class PlayerState:
    """Mutable runtime state for the active playback session."""

    debug: bool = False
    playlist: str = "default"
    playlist_type: str = "playlist"
    reload: bool = False
    paused: bool = False
    num_songs: int = 0
    count: int = 0
    song_dict: dict[int, tuple[str, str]] = field(default_factory=dict)
    playlist_songs: dict[int, tuple[str, str]] = field(default_factory=dict)
    playlist_num_songs: int = 0
    smart_queue_active: bool = False
    queue_sources: dict[int, str] = field(default_factory=dict)
    entry_source: str = "auto"
    history: list[tuple[str, str]] = field(default_factory=list)
    repeat: bool = False

    def reset(self) -> None:
        """Reset transient playback state when reloading or switching playlists."""
        self.num_songs = 0
        self.count = 0
        self.paused = False
        self.reload = False
        self.song_dict = {}
        self.playlist_songs = {}
        self.playlist_num_songs = 0
        self.smart_queue_active = False
        self.queue_sources = {}
        self.entry_source = "auto"
        self.repeat = False

    def bounds_check(self) -> None:
        """Wrap the current song index back within the queue bounds."""
        if self.num_songs > 0 and self.count >= self.num_songs:
            self.count = self.count % self.num_songs

    def current_song(self) -> tuple[str, str]:
        """Return the ``(filename, filepath)`` tuple for the active queue index."""
        return self.song_dict[self.count]
