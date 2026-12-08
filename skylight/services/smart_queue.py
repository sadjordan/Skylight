"""Smart song scoring (30-day rolling window) and 4+1 dynamic queue generator."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from skylight.config import SmartQueueConfig
from skylight.db.log_repository import LISTEN_EVENT_TYPES, ListeningLogEntry
from skylight.db.song_repository import SongRecord

_ACTUAL_LISTEN_TYPES = frozenset(
    t for t in LISTEN_EVENT_TYPES if t != "legacy_listen"
)


def normalize_artist(artist_name: str | None) -> str:
    """Normalize an artist name for case-insensitive matching."""
    return (artist_name or "").strip().lower()


def compute_percentile(values: list[float], percentile: float) -> float:
    """Compute the interpolated percentile (0–100) of ``values``."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = (percentile / 100.0) * (len(ordered) - 1)
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return ordered[low]
    weight = pos - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


@dataclass(frozen=True)
class QueueSelection:
    """A song chosen for the dynamic queue and the strategy that selected it."""

    song: SongRecord
    source: str  # "point_system" | "random" | "fallback"
    points: float


class SmartQueueEngine:
    """Computes rolling-window points and selects dynamic queues with cooldowns."""

    def __init__(self, config: SmartQueueConfig) -> None:
        self.config = config

    def compute_song_points(
        self,
        songs: list[SongRecord],
        events: list[ListeningLogEntry],
    ) -> dict[str, float]:
        """Compute rolling-window points per ``file_directory``."""
        pts_cfg = self.config.points
        points: dict[str, float] = {song.file_directory: 0.0 for song in songs}
        artist_bonus_earned: dict[str, float] = {
            song.file_directory: 0.0 for song in songs
        }

        song_artist_by_path: dict[str, str] = {}
        songs_by_artist: dict[str, list[str]] = {}
        for song in songs:
            norm_art = normalize_artist(song.artist_name)
            song_artist_by_path[song.file_directory] = norm_art
            if norm_art:
                songs_by_artist.setdefault(norm_art, []).append(
                    song.file_directory
                )

        direct_point_map = {
            "listen": pts_cfg.listen,
            "skipped_to_listen": pts_cfg.skipped_to_and_listened,
            "play_cmd_listen": pts_cfg.play_command_and_listened,
            "replay_listen": pts_cfg.replayed_and_listened,
            "skip_next": pts_cfg.skip_next,
            "skip_shuffle": pts_cfg.skip_shuffle,
            "skip_play_other": pts_cfg.skip_play_other,
            "skip_playlist_switch": pts_cfg.skip_playlist_switch,
        }

        for event in events:
            etype = event.event_type
            is_listen = False
            if etype == "legacy_listen":
                if not self.config.include_legacy_listens:
                    continue
                direct_delta = pts_cfg.listen
                is_listen = True
            elif etype in _ACTUAL_LISTEN_TYPES:
                direct_delta = direct_point_map.get(etype, pts_cfg.listen)
                is_listen = True
            else:
                direct_delta = direct_point_map.get(etype, 0.0)

            if event.song in points:
                points[event.song] += direct_delta

            if is_listen and pts_cfg.artist_listen_bonus != 0.0:
                norm_art = normalize_artist(event.artist_name) or song_artist_by_path.get(
                    event.song, ""
                )
                if not norm_art:
                    continue
                for target_path in songs_by_artist.get(norm_art, []):
                    if (
                        not pts_cfg.artist_include_self
                        and target_path == event.song
                    ):
                        continue
                    remaining_cap = (
                        pts_cfg.artist_bonus_cap
                        - artist_bonus_earned[target_path]
                    )
                    if remaining_cap <= 0.0:
                        continue
                    applied = min(pts_cfg.artist_listen_bonus, remaining_cap)
                    artist_bonus_earned[target_path] += applied
                    points[target_path] += applied

        return points

    def _is_on_random_cooldown(
        self, song: SongRecord, current_seq: int
    ) -> bool:
        return song.random_cooldown_until > current_seq

    def _is_on_point_cooldown(
        self, song: SongRecord, current_seq: int
    ) -> bool:
        if song.point_cooldown_until > current_seq:
            return True
        if (
            self.config.cooldowns.skip_cooldown_blocks_point_system
            and self._is_on_random_cooldown(song, current_seq)
        ):
            return True
        return False

    def generate_queue(
        self,
        songs: list[SongRecord],
        events: list[ListeningLogEntry],
        current_seq: int,
        *,
        exclude_paths: set[str] | None = None,
        rng: random.Random | None = None,
    ) -> list[QueueSelection]:
        """Generate up to ``queue_size`` songs using 4+1 weighted + random logic."""
        if not songs:
            return []

        rand = rng or random.Random()
        excluded = set(exclude_paths or ())
        if len(excluded) >= len(songs):
            excluded.clear()

        points_map = self.compute_song_points(songs, events)
        target_total = min(self.config.queue_size, len(songs))
        point_target = min(self.config.point_system_slots, target_total)

        picked_paths: set[str] = set()
        selections: list[QueueSelection] = []

        # 1. Weighted random selection for positive-point, non-cooldown tracks
        point_pool = [
            s
            for s in songs
            if s.file_directory not in excluded
            and not self._is_on_point_cooldown(s, current_seq)
            and points_map[s.file_directory] > 0.0
        ]
        while len(selections) < point_target and point_pool:
            weights = [points_map[s.file_directory] for s in point_pool]
            chosen = rand.choices(point_pool, weights=weights, k=1)[0]
            point_pool.remove(chosen)
            picked_paths.add(chosen.file_directory)
            selections.append(
                QueueSelection(
                    song=chosen,
                    source="point_system",
                    points=points_map[chosen.file_directory],
                )
            )

        # 2. Random selection fills remaining slots (1 normally, more if point pool < 4)
        remaining_slots = target_total - len(selections)
        if remaining_slots > 0:
            median_pts = compute_percentile(
                list(points_map.values()),
                self.config.random_selection.percentile,
            )
            max_thresh = self.config.random_selection.max_points_threshold

            random_pool = [
                s
                for s in songs
                if s.file_directory not in excluded
                and s.file_directory not in picked_paths
                and not self._is_on_random_cooldown(s, current_seq)
                and (
                    points_map[s.file_directory] <= max_thresh
                    or points_map[s.file_directory] <= median_pts
                )
            ]
            if random_pool:
                count = min(remaining_slots, len(random_pool))
                for chosen in rand.sample(random_pool, k=count):
                    picked_paths.add(chosen.file_directory)
                    selections.append(
                        QueueSelection(
                            song=chosen,
                            source="random",
                            points=points_map[chosen.file_directory],
                        )
                    )

        # 3. Fallback if random_pool had fewer candidates than remaining_slots
        remaining_slots = target_total - len(selections)
        if remaining_slots > 0:
            eligible_any = [
                s
                for s in songs
                if s.file_directory not in excluded
                and s.file_directory not in picked_paths
                and not self._is_on_random_cooldown(s, current_seq)
            ]
            if eligible_any:
                count = min(remaining_slots, len(eligible_any))
                for chosen in rand.sample(eligible_any, k=count):
                    picked_paths.add(chosen.file_directory)
                    selections.append(
                        QueueSelection(
                            song=chosen,
                            source="fallback",
                            points=points_map[chosen.file_directory],
                        )
                    )

        remaining_slots = target_total - len(selections)
        if remaining_slots > 0:
            # Final relaxation when all remaining songs are on cooldown
            relaxed = sorted(
                (
                    s
                    for s in songs
                    if s.file_directory not in picked_paths
                ),
                key=lambda s: (
                    s.random_cooldown_until,
                    s.point_cooldown_until,
                ),
            )
            for chosen in relaxed[:remaining_slots]:
                picked_paths.add(chosen.file_directory)
                selections.append(
                    QueueSelection(
                        song=chosen,
                        source="fallback",
                        points=points_map[chosen.file_directory],
                    )
                )

        rand.shuffle(selections)
        return selections
