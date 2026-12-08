"""Unit tests for v0.4 Smart Song Playing System and Dynamic Queuing."""

from __future__ import annotations

import json
import os
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from skylight.audio.player import MusicPlayer
from skylight.config import (
    AppConfig,
    PlayerState,
    SmartQueueConfig,
    load_smart_queue_config,
)
from skylight.db import (
    Database,
    LogRepository,
    PlaylistRepository,
    SongRepository,
)
from skylight.db.database import utc_days_ago_str
from skylight.db.log_repository import ListeningLogEntry
from skylight.db.song_repository import SongRecord
from skylight.services.smart_queue import SmartQueueEngine


def _make_song(
    song_id: int,
    name: str,
    artist: str | None = None,
    *,
    point_cd: int = 0,
    random_cd: int = 0,
    streak: int = 0,
) -> SongRecord:
    return SongRecord(
        song_id=song_id,
        file_directory=f"music/{name}.mp3",
        lyrics=None,
        artist_name=artist,
        song_name=name,
        error=None,
        downloaded_from=None,
        times_listened=0,
        times_skipped=0,
        last_listened_to=None,
        consecutive_skips=streak,
        point_cooldown_until=point_cd,
        random_cooldown_until=random_cd,
    )


class SmartQueueUnitTests(unittest.TestCase):
    """Test JSON config, DB migrations, scoring, cooldowns, and player hooks."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "smart_test.db")
        self.db = Database(self.db_path)
        self.db.initialize()
        self.song_repo = SongRepository(self.db, default_playlist="default")
        self.playlist_repo = PlaylistRepository(
            self.db, default_playlist="default"
        )
        self.log_repo = LogRepository(self.db)
        self.playlist_repo.universal_playlist()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_load_smart_queue_config_creates_and_overrides(self) -> None:
        cfg_path = Path(self.temp_dir.name) / "sq.json"
        default_cfg = load_smart_queue_config(cfg_path)
        self.assertTrue(cfg_path.exists())
        self.assertEqual(default_cfg.queue_size, 5)
        self.assertEqual(default_cfg.point_system_slots, 4)
        self.assertEqual(default_cfg.random_slots, 1)
        self.assertFalse(default_cfg.include_legacy_listens)
        self.assertEqual(default_cfg.points.artist_bonus_cap, 10.0)
        self.assertEqual(default_cfg.points.skip_next, 0.0)

        custom = {"queue_size": 7, "points": {"artist_bonus_cap": 4}}
        cfg_path.write_text(json.dumps(custom), encoding="utf-8")
        loaded = load_smart_queue_config(cfg_path)
        self.assertEqual(loaded.queue_size, 7)
        self.assertEqual(loaded.points.artist_bonus_cap, 4.0)

    def test_legacy_db_migration_tags_legacy_listens_and_default_playlist(
        self,
    ) -> None:
        legacy_db_path = os.path.join(self.temp_dir.name, "legacy.db")
        conn = sqlite3.connect(legacy_db_path)
        conn.execute(
            """
            CREATE TABLE allsongs (
                song_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                file_directory TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE playlist (
                playlist_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                playlist_name TEXT NOT NULL,
                playlist_song TEXT,
                playlist_created_on TEXT NOT NULL,
                playlist_switched_to INTEGER NOT NULL,
                playlist_songs_listened INTEGER NOT NULL,
                deleted INTEGER DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE listening_log (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                song TEXT NOT NULL,
                date_time TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO playlist (
                playlist_name, playlist_created_on,
                playlist_switched_to, playlist_songs_listened
            ) VALUES ('default', '2026-01-01 00:00:00', 0, 0)
            """
        )
        conn.execute(
            """
            INSERT INTO playlist (
                playlist_name, playlist_created_on,
                playlist_switched_to, playlist_songs_listened
            ) VALUES ('Chill', '2026-01-01 00:00:00', 0, 0)
            """
        )
        conn.execute(
            """
            INSERT INTO listening_log (song, date_time)
            VALUES ('music/OldSong.mp3', '2026-12-01 00:00:00')
            """
        )
        conn.commit()
        conn.close()

        migrated_db = Database(legacy_db_path)
        migrated_db.initialize()
        pl_repo = PlaylistRepository(migrated_db)
        log_repo = LogRepository(migrated_db)
        song_repo = SongRepository(migrated_db)

        self.assertTrue(pl_repo.is_smart_queue_enabled("default"))
        self.assertFalse(pl_repo.is_smart_queue_enabled("Chill"))
        self.assertEqual(song_repo.get_global_play_seq(), 0)

        entries = log_repo.get_listening_logs()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].event_type, "legacy_listen")

    def test_point_calculation_rules_and_artist_bonus_cap(self) -> None:
        cfg = SmartQueueConfig()
        engine = SmartQueueEngine(cfg)
        songs = [
            _make_song(1, "A1", "Muse"),
            _make_song(2, "A2", "muse"),
            _make_song(3, "B1", "Coldplay"),
        ]
        events = [
            # legacy_listen excluded by default
            ListeningLogEntry(1, "music/B1.mp3", "2026-12-08 00:00:00", "legacy_listen"),
            # A1 listened 12 times -> 12 direct + artist bonus capped at 10
            *[
                ListeningLogEntry(
                    i + 2, "music/A1.mp3", "2026-12-08 00:00:00", "listen", "Muse"
                )
                for i in range(12)
            ],
            # B1 skipped_to_listen (3) + replay_listen (5) + 2*artist(1) = 10
            ListeningLogEntry(20, "music/B1.mp3", "2026-12-08 00:00:00", "skipped_to_listen", "Coldplay"),
            ListeningLogEntry(21, "music/B1.mp3", "2026-12-08 00:00:00", "replay_listen", "Coldplay"),
            # skip_next gives 0 points
            ListeningLogEntry(22, "music/B1.mp3", "2026-12-08 00:00:00", "skip_next", "Coldplay"),
        ]
        pts = engine.compute_song_points(songs, events)
        self.assertEqual(pts["music/A1.mp3"], 22.0)  # 12 + 10 cap
        self.assertEqual(pts["music/A2.mp3"], 10.0)  # 0 + 10 cap (case-insensitive)
        self.assertEqual(pts["music/B1.mp3"], 10.0)  # 3 + 5 + 2 artist bonus

    def test_thirty_day_window_excludes_old_events_not_cooldowns(self) -> None:
        self.song_repo.add_downloaded_song(
            "music/SongA.mp3", "https://yt/a", artist_name="ArtistA", song_name="SongA"
        )
        old_ts = utc_days_ago_str(40)
        recent_ts = utc_days_ago_str(2)
        self.log_repo.log_listen(
            "music/SongA.mp3", date_time=old_ts, event_type="listen", artist_name="ArtistA"
        )
        self.log_repo.log_listen(
            "music/SongA.mp3", date_time=recent_ts, event_type="play_cmd_listen", artist_name="ArtistA"
        )
        # Skip once -> cooldown 15 regardless of 30d window
        self.song_repo.record_skip(
            "music/SongA.mp3", "skip_next", current_seq=10
        )

        since_30d = utc_days_ago_str(30)
        events_30d = self.log_repo.get_events_since(since_30d)
        self.assertEqual(len(events_30d), 1)
        self.assertEqual(events_30d[0].event_type, "play_cmd_listen")

        rec = self.song_repo.get_song_record("music/SongA.mp3")
        assert rec is not None
        self.assertEqual(rec.random_cooldown_until, 25)  # 10 + 15

    def test_queue_generation_4_plus_1_cold_start_and_cooldowns(self) -> None:
        cfg = SmartQueueConfig()
        engine = SmartQueueEngine(cfg)

        # Cold start: 10 songs all at 0 points -> random pool backfills all 5
        cold_songs = [_make_song(i, f"Cold{i}") for i in range(1, 11)]
        cold_queue = engine.generate_queue(
            cold_songs, [], current_seq=0, rng=random.Random(42)
        )
        self.assertEqual(len(cold_queue), 5)
        self.assertTrue(all(sel.source == "random" for sel in cold_queue))

        # 5 high-point songs (1 on point cooldown, 1 on random skip cooldown) + 5 zero-point songs
        songs = [
            _make_song(1, "Hot1"),
            _make_song(2, "Hot2"),
            _make_song(3, "Hot3"),
            _make_song(4, "Hot4"),
            _make_song(5, "HotCooldown", point_cd=20),
            _make_song(6, "HotSkipped", random_cd=20),
            _make_song(7, "Zero1"),
            _make_song(8, "Zero2"),
            _make_song(9, "ZeroSkipped", random_cd=20),
            _make_song(10, "Zero3"),
        ]
        events = [
            ListeningLogEntry(i, f"music/Hot{i}.mp3", "2026-12-08 00:00:00", "play_cmd_listen")
            for i in range(1, 5)
        ] + [
            ListeningLogEntry(5, "music/HotCooldown.mp3", "2026-12-08 00:00:00", "replay_listen"),
            ListeningLogEntry(6, "music/HotSkipped.mp3", "2026-12-08 00:00:00", "replay_listen"),
        ]

        picks = engine.generate_queue(
            songs, events, current_seq=5, rng=random.Random(1)
        )
        picked_paths = {p.song.file_directory for p in picks}
        sources = [p.source for p in picks]

        self.assertEqual(len(picks), 5)
        self.assertEqual(sources.count("point_system"), 4)
        self.assertEqual(sources.count("random"), 1)
        self.assertNotIn("music/HotCooldown.mp3", picked_paths)
        self.assertNotIn("music/HotSkipped.mp3", picked_paths)
        self.assertNotIn("music/ZeroSkipped.mp3", picked_paths)

    def test_distinct_skip_columns_tiers_and_listen_streak_reset(self) -> None:
        self.song_repo.add_downloaded_song("music/S.mp3", "https://yt/s")
        tiers = (15, 30, 45, 100)

        for seq, expected_until in ((0, 15), (0, 30), (0, 45), (0, 100), (0, 100)):
            self.song_repo.record_skip(
                "music/S.mp3",
                "skip_next",
                random_skip_tiers=tiers,
                triggers_cooldown=True,
                current_seq=seq,
            )
            rec = self.song_repo.get_song_record("music/S.mp3")
            assert rec is not None
            self.assertEqual(rec.random_cooldown_until, expected_until)

        # Non-trigger skips increment their own columns without escalating streak
        self.song_repo.record_skip(
            "music/S.mp3", "skip_shuffle", triggers_cooldown=False
        )
        self.song_repo.record_skip(
            "music/S.mp3", "skip_play_other", triggers_cooldown=False
        )
        self.song_repo.record_skip(
            "music/S.mp3", "skip_playlist_switch", triggers_cooldown=False
        )

        rec = self.song_repo.get_song_record("music/S.mp3")
        assert rec is not None
        self.assertEqual(rec.skips_next, 5)
        self.assertEqual(rec.skips_shuffle, 1)
        self.assertEqual(rec.skips_play_other, 1)
        self.assertEqual(rec.skips_playlist_switch, 1)
        self.assertEqual(rec.times_skipped, 8)
        self.assertEqual(rec.consecutive_skips, 5)

        # Full listen resets consecutive_skips to 0
        self.song_repo.increment_listened("music/S.mp3", reset_skip_streak=True)
        rec_after = self.song_repo.get_song_record("music/S.mp3")
        assert rec_after is not None
        self.assertEqual(rec_after.consecutive_skips, 0)

    def test_listening_log_filters_skips_by_default(self) -> None:
        self.log_repo.log_listen("music/A.mp3", event_type="listen")
        self.log_repo.log_listen("music/B.mp3", event_type="skip_next")
        self.assertEqual(len(self.log_repo.get_listening_logs()), 1)
        self.assertEqual(
            len(self.log_repo.get_listening_logs(include_skips=True)), 2
        )

    @patch("skylight.audio.player.pygame")
    def test_music_player_smart_mode_vs_static_playlist(
        self, _mock_pygame: MagicMock
    ) -> None:
        music_dir = Path(self.temp_dir.name) / "music"
        music_dir.mkdir(exist_ok=True)
        for i in range(1, 8):
            self.song_repo.add_downloaded_song(
                f"{music_dir}/Track{i}.mp3",
                f"https://yt/{i}",
                artist_name="Artist",
                song_name=f"Track{i}",
            )

        self.playlist_repo.create_playlists("CustomStatic")
        self.playlist_repo.select_playlist("CustomStatic")
        self.playlist_repo.add_song(f"{music_dir}/Track1.mp3")
        self.playlist_repo.add_song(f"{music_dir}/Track2.mp3")

        config = AppConfig(default_directory=str(music_dir), db_file=self.db_path)
        state = PlayerState(playlist="default")
        player = MusicPlayer(
            config=config,
            state=state,
            song_repo=self.song_repo,
            playlist_repo=self.playlist_repo,
            log_repo=self.log_repo,
        )

        # Default playlist uses 5-song smart queue while keeping all 7 in playlist_songs
        player.load_playlist_queue()
        self.assertTrue(state.smart_queue_active)
        self.assertEqual(state.num_songs, 5)
        self.assertEqual(state.playlist_num_songs, 7)

        # play <song> works even for a song outside the 5-song smart queue
        queued_names = {state.song_dict[i][0] for i in range(state.num_songs)}
        outside = next(
            f"Track{i}.mp3"
            for i in range(1, 8)
            if f"Track{i}.mp3" not in queued_names
        )
        player.play_by_query(outside.replace(".mp3", ""))
        self.assertEqual(player._pending_entry_source, "play_cmd")
        self.assertEqual(state.song_dict[state.count + 1][0], outside)

        # Custom playlist stays in static mode
        state.reset()
        state.playlist = "CustomStatic"
        player.load_playlist_queue()
        self.assertFalse(state.smart_queue_active)
        self.assertEqual(state.num_songs, 2)
