# Skylight Architecture & Developer Reference

> **Purpose:** Reference documentation for contributors and LLMs describing the package layout, module responsibilities, Command Registry architecture, database schema, and remaining edge cases.

---

## 1. Directory & File Structure

```text
Skylight/
├── The_Skylight.py                  # Root entry point (thin wrapper calling skylight.app.main)
├── music_player.sh                  # Shell launcher invoking The_Skylight.py
├── AGENTS.md                        # Agent workflow and verification checklist
├── smart_queue_config.json          # Dynamic JSON config for smart queue weights, cooldowns, and ratios
├── Documentation/
│   ├── ARCHITECTURE.md              # This file: architecture, responsibilities, and bug log
│   ├── Change_Log.md                # Change log
│   └── Version Notes/               # Per-version notes (0.2.md, 0.3.md, 0.4.md)
├── README.md                        # Feature list, roadmap, and notes
├── requirements.txt                 # Python dependencies
├── songs.db                         # SQLite database (allsongs, playlist, listening_log, audit_log)
├── music/                           # Local MP3 audio storage directory
├── skylight/
│   ├── __init__.py                  # Package marker
│   ├── config.py                    # Static AppConfig & mutable PlayerState dataclasses
│   ├── cli_helpers.py               # Shared yes/no confirmation & $EDITOR helpers
│   ├── app.py                       # SkylightApp composition root & asyncio loop
│   ├── db/
│   │   ├── __init__.py              # Exports Database, SongRepository, PlaylistRepository, LogRepository
│   │   ├── database.py              # SQLite connection context manager, UTC helper, schema setup
│   │   ├── song_repository.py       # allsongs CRUD, music/ sync, lyrics/metadata/stats queries
│   │   ├── playlist_repository.py   # playlist CRUD, ID list serialization, description editing, stats
│   │   └── log_repository.py        # listening_log & audit_log persistence and queries
│   ├── audio/
│   │   ├── __init__.py              # Exports MusicPlayer
│   │   └── player.py                # pygame.mixer playback loop, queue controls, play/skip telemetry
│   ├── services/
│   │   ├── __init__.py              # Package marker
│   │   ├── album_service.py         # iTunes/MusicBrainz album discovery and YouTube candidate ranking
│   │   ├── search.py                # RapidFuzz fuzzy search (filename + metadata) & queue index lookup
│   │   ├── downloader.py            # YouTube search/download, transient retries, optional browser cookies, dup guard
│   │   ├── duplicates.py            # Download duplicate check & SHA-256 / near-title library scanner
│   │   ├── lyrics.py                # Keyless LRCLIB -> lyrics.ovh fallback chain & candidate lookup
│   │   ├── lyrics_worker.py         # Auto-starting background asyncio worker for missing lyrics
│   │   ├── smart_queue.py           # 30-day rolling points engine & 4+1 dynamic queue generator
│   │   └── qrcode_service.py        # Terminal ASCII QR rendering
│   └── commands/
│       ├── __init__.py              # Exports CommandRegistry, CommandSpec, CommandContext, build_default_registry
│       ├── album_commands.py        # Album search, ordered download, listing, playback, and info commands
│       ├── registry.py              # Command matching, dispatch, audit logging, and auto-generated `help`
│       ├── playback_commands.py     # Playback, queue-inspection, `queue mode`, and `queue scores` commands
│       ├── playlist_commands.py     # Playlist management & `playlist info` commands
│       ├── media_commands.py        # Download, lyrics (`reset`/`status`/`auto`/`retry`), `duplicates`, `info`, `stats top`, `logs`, QR
│       └── system_commands.py       # help, reload, quit, and hidden debug/legacy commands
└── tests/
    ├── __init__.py                  # Test package marker
    ├── test_registry.py             # Unit tests for CommandRegistry & help formatting
    ├── test_repositories.py         # Unit tests for database migrations, repositories, logs, sync, and stats
    ├── test_player_and_search.py    # Unit tests for MusicPlayer & fuzzy/metadata search helpers
    ├── test_album_service.py        # Album provider query, merging, and relevance-ranking tests
    ├── test_album_commands.py       # Album download authentication-failure handling
    ├── test_lyrics.py               # Unit tests for keyless lyrics fallback, worker, & `lyrics reset`
    ├── test_duplicates.py           # Unit tests for duplicate detection & download duplicate guard
    ├── test_downloader.py           # Unit tests for yt-dlp fallbacks, JS runtimes, & query error handling
    └── test_smart_queue.py          # Unit tests for 30d smart queue scoring, skip telemetry, cooldowns, & migrations
```

---

## 2. File & Module Responsibilities

### Root, Helpers & Composition
- **[The_Skylight.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/The_Skylight.py)**: Canonical CLI entry point. Imports and executes `skylight.app.main()`.
- **[skylight/app.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/app.py)**: Composition root (`SkylightApp`). Instantiates `AppConfig`, `PlayerState`, `Database`, repositories, services, `MusicPlayer`, `LyricsWorker`, and `CommandRegistry`; auto-starts `LyricsWorker` alongside `asyncio.gather(player.run_loop(), user_controls())`.
- **[skylight/config.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/config.py)**: Defines immutable `AppConfig`, JSON-backed `SmartQueueConfig` (`load_smart_queue_config()`), and mutable `PlayerState` (active queue, full `playlist_songs`, `history`, `entry_source`).
- **[skylight/cli_helpers.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/cli_helpers.py)**: Shared `prompt_yes_no()` and `edit_text_in_editor()` (`$EDITOR` / `nano` / `vi` temp-file helper).

### Database Layer (`skylight/db/`)
- **[skylight/db/database.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/database.py)**: Owns `Database` (context-managed SQLite connections with `timeout=10.0`, `initialize()` schema creation, legacy `ensure_playlist_deleted_column()`) and `utc_now_str()` returning UTC `"%Y-%m-%d %H:%M:%S"`.
- **[skylight/db/song_repository.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/song_repository.py)**: Owns `SongRepository` and `SongRecord`: `sync_directory()`, downloaded song insertion with metadata, lyrics + `error` tracking (`NULL`/`0`/`1`), `increment_listened()` / `increment_skipped()`, `get_song_record()`, `get_top_songs()`, and metadata lookup maps.
- **[skylight/db/playlist_repository.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/playlist_repository.py)**: Owns `PlaylistRepository` and `PlaylistInfo`: CRUD, list-based `playlist_song` ID parsing/serialization with duplicate-add protection, replace/append/`$EDITOR` description editing, `record_playlist_switch()`, `increment_playlist_songs_listened()`, and `get_playlist_info()`.
- **[skylight/db/log_repository.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/log_repository.py)**: Owns `LogRepository`, `ListeningLogEntry`, and `AuditLogEntry`: appends UTC entries to `listening_log` when tracks finish playing and to `audit_log` whenever commands are dispatched.

### Audio Layer (`skylight/audio/`)
- **[skylight/audio/player.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/audio/player.py)**: Owns `MusicPlayer`. Wraps `pygame.mixer` calls, syncs `music/` and populates the queue on playlist load, handles empty playlists safely, and records `times_listened` / `last_listened_to` / `times_skipped` / `playlist_songs_listened` plus `listening_log` entries.

### Services (`skylight/services/`)
- **[skylight/services/album_service.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/album_service.py)**: Searches iTunes, MusicBrainz, and Deezer (with fuzzy MusicBrainz / album-only typo fallback and YouTube playlist fallback for obscure/unreleased releases), ranks candidates by album and artist relevance, fetches/serializes ordered tracklists, and ranks YouTube track candidates.
- **[skylight/services/search.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/search.py)**: Fuzzy matching via `rapidfuzz` across filenames and optional `"artist - song_name"` metadata, plus queue index resolution.
- **[skylight/services/downloader.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/downloader.py)**: `YouTubeDownloader` with `node`/`deno` JS runtime detection, `remote_components: ["ejs:github"]` for YouTube JS challenge solving, `VideosSearch` → `yt-dlp` `ytsearch` fallback, cookie-aware multi-client strategies, `bestaudio[ext!=mhtml]/bestaudio/best` format filtering, bounded retries for transient download errors, explicit session-only browser-cookie configuration, sanitized filename resolution via `prepare_filename()`, pre-download duplicate checks, and `artist_name` / `song_name` metadata extraction.
- **[skylight/services/duplicates.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/duplicates.py)**: `DuplicateDetector`, YouTube video ID normalization, SHA-256 binary duplicate detection, and normalized near-title matching.
- **[skylight/services/lyrics.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/lyrics.py)**: Keyless lyrics pipeline (`LRCLIB` -> `lyrics.ovh`), filename normalization, and multi-candidate lookup (`DuckDuckGo/Genius`, `LRCLIB search`, filename heuristic) for `lyrics reset`.
- **[skylight/services/lyrics_worker.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/lyrics_worker.py)**: `LyricsWorker` background `asyncio` task that starts on launch, prioritizes the active track/queue, and backfills `allsongs` where `lyrics IS NULL AND error IS NULL`.
- **[skylight/services/smart_queue.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/smart_queue.py)**: `SmartQueueEngine` computing rolling 30-day points (with `artist_bonus_cap` and `legacy_listen` exclusion), 50th-percentile / `<= 0` random selection filtering, persistent song-count cooldowns, and `4+1` weighted + random queue generation.
- **[skylight/services/qrcode_service.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/qrcode_service.py)**: Renders terminal ASCII QR codes via `qrcode`.

### Command Registry & Handlers (`skylight/commands/`)
- **[skylight/commands/registry.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/registry.py)**: `CommandSpec` (with optional `examples`), `CommandContext`, and `CommandRegistry` with longest-trigger-first matching, `audit_log` recording, and auto-generated `help` / `help <topic>`.
- **[skylight/commands/__init__.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/__init__.py)**: Exports `build_default_registry()`.
- **[skylight/commands/album_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/album_commands.py)**: `query album`, ordered album download, `album retry`, `album`, `album play`, and `album info`; failed album downloads are marked for retry.
- **[skylight/commands/playback_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/playback_commands.py)**: `pause` (` `, `k`), `next` (`l`), `prev` (`j`), `random` (`R`), `repeat` (`r`), `play`, `upnext` (`>`), `previous` (`<`), `now` (`n`), `queue` (`q`), `shuffle` (`s`), `queue mode`, `queue scores`.
- **[skylight/commands/playlist_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/playlist_commands.py)**: `playlist`, `playlist create`, `playlist select`, `playlist add`, `playlist remove`, `playlist switch`, `playlist description`, `playlist description -e`, `playlist info`, `playlist delete`.
- **[skylight/commands/media_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/media_commands.py)**: `query`, `download`, `youtube auth`, `lyrics`, `lyrics -c`, `lyrics search`, `lyrics status`, `lyrics auto`, `lyrics retry`, `lyrics reset`, `duplicates`, `info`, `stats top`, `logs listening`, `logs audit`, `link -c -qr`.
- **[skylight/commands/system_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/system_commands.py)**: `help` (`h`, `?`), `reload`, `quit` (`Q`), and hidden legacy/debug triggers.

---

## 3. Command Registry Architecture

1. **Adding a new command** requires no edits to a central `if/elif` block:
   - Add a handler function inside the appropriate `register_*_commands(registry)` function (or a new module registered in `build_default_registry()`).
   - Decorate it with `@registry.command(name=..., aliases=..., usage=..., description=..., examples=..., category=..., accepts_args=...)`.
2. **Matching order**:
   - Single space (`" "`) is matched before stripping whitespace so Space + Enter continues to toggle pause.
   - All other triggers are matched longest-trigger-first so multi-word subcommands (e.g., `playlist description -e`, `lyrics reset`, `stats top`, `logs listening`) always take precedence over shorter prefixes (`playlist`, `lyrics`).
3. **Auto-generated help**:
   - Typing `help`, `h`, or `?` groups all non-hidden `CommandSpec` entries by `category`.
   - Typing `help <command>` displays matching commands or subcommand groups along with usage examples.

---

## 4. Database Schema (`songs.db`)

All timestamps generated by Skylight (`playlist_created_on`, `playlist_last_accessed`, `last_listened_to`, `listening_log.date_time`, `audit_log.date_time`) are stored in **UTC** (`"%Y-%m-%d %H:%M:%S"`).

- **`allsongs`**: `song_id` (PK), `file_directory`, `lyrics`, `artist_name`, `song_name`, `error` (`NULL` = pending, `0` = cached, `1` = failed), `downloaded_from`, `times_listened`, `times_skipped`, `last_listened_to`, `skips_next`, `skips_shuffle`, `skips_play_other`, `skips_playlist_switch`, `consecutive_skips`, `point_cooldown_until`, `random_cooldown_until`
- **`playlist`**: `playlist_id` (PK), `playlist_name`, `playlist_song` (comma-delimited `song_id`s with trailing comma), `playlist_description`, `playlist_created_on`, `playlist_switched_to`, `playlist_songs_listened`, `playlist_last_accessed`, `deleted`, `smart_queue_enabled` (`1` for `default`, `0` otherwise), `playlist_type` (`playlist` or `album`), `artist_name`, `album_download_error` (`1` if one or more album tracks failed, otherwise `0`), `album_tracks_json` (persisted JSON tracklist for offline-resilient `album retry`)
- **`listening_log`**: `log_id` (PK), `song` (`file_directory`), `date_time`, `event_type` (`legacy_listen` for pre-v0.4 rows; `listen`, `skipped_to_listen`, `play_cmd_listen`, `replay_listen`, `skip_next`, `skip_shuffle`, `skip_play_other`, `skip_playlist_switch`), `artist_name`
- **`audit_log`**: `log_id` (PK), `action` (CLI command entered by user), `date_time`
- **`app_state`**: `key` (PK), `value` (stores `global_play_seq` for persistent cooldown tracking)

---

## 5. Remaining Edge Cases & Environment Notes

1. **Process termination ([system_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/system_commands.py))**:
   - `cmd_quit` still calls `os._exit(0)` rather than cancelling `asyncio` tasks gracefully.
2. **Queue index offset in `playlist remove` ([playlist_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/playlist_commands.py))**:
   - Preserves the `count != 0` `+ 1` index adjustment from the original script; needs end-to-end interactive verification.
3. **Local `.venv` runtime note**:
   - In the current Python 3.14.2 `.venv`, `pygame.mixer` is unavailable (`NotImplementedError: mixer module not available`), so live audio playback requires a Python/pygame build with `SDL_mixer` support.
4. **Album search and download reliability**:
   - Album discovery queries iTunes, MusicBrainz, and Deezer, falling back to fuzzy Lucene / album-only queries (for typos or less popular albums) and YouTube album playlist search. Metadata-provider results do not guarantee that a matching YouTube recording is available.
   - Downloads enable `remote_components: ["ejs:github"]` alongside `node`/`deno` JS runtimes (requiring `yt-dlp[default]` / `yt-dlp-ejs` in the active venv), use `bestaudio[ext!=mhtml]/bestaudio/best`, and skip cookie-incompatible `android`/`android_vr` clients when `youtube auth <browser>` is active. Browser cookies are off by default and are never persisted by Skylight.
   - Incomplete album rows retain `album_download_error = 1` and persist `album_tracks_json` so `album retry <album name>` replays the saved tracklist directly (falling back to external search only for older albums without `album_tracks_json`), skips tracks already in the library, retries missing tracks, and clears the flag only after all tracks are available.

---

## 6. Flutter Mobile Project (`skylight_mobile/`)

The Flutter app is a separate project from the Python CLI. The Python application remains the behavioral reference; its audio, downloader, and database implementations are not imported directly into Flutter.

```text
skylight_mobile/
├── lib/
│   ├── app/                 # App composition, navigation, and shared theme
│   ├── core/
│   │   ├── database/        # SQLite open/configuration and schema migrations
│   │   └── providers/       # Application-wide Riverpod providers
│   ├── features/
│   │   ├── library/
│   │   ├── playlists/
│   │   ├── player/
│   │   ├── queue/
│   │   ├── settings/
│   │   └── statistics/
│   └── shared/widgets/      # Reusable presentation components
└── test/
    ├── core/database/       # SQLite schema and persistence tests
    ├── features/library/    # Local import, duplicate, and title-search tests
    ├── features/playlists/   # Playlist CRUD and membership tests
    └── features/queue/      # Queue persistence and playback policy tests
```

### Current application foundation

- `main.dart` starts the app inside a Riverpod `ProviderScope`.
- `app/` owns the navigation shell, application composition, `AppColors`, and light/dark `ThemeData`.
- The library accepts user-selected audio files, copies them into app-managed storage, reads supported tags off the UI isolate, calculates a streaming SHA-256 fingerprint, and skips byte-identical imports. Title search supports case-insensitive, partial, and typo-tolerant matching.
- `player/` wraps `just_audio` with an `audio_service` handler for system controls, background playback, queue playback, and a persistent mini-player. Repeat cycles off/all/one; shuffle is toggleable. Previous restarts the current track at or after three seconds, otherwise it selects the previous queue item. Playback stops at the end unless repeat-all is enabled.
- `queue/` displays the active queue and supports adding from the library, reordering, removing, and selecting queue items. Queue order, current item, playback position, repeat/shuffle modes, and active playlist context are persisted; restored playback remains paused until the user resumes.
- `playlists/` supports creating, listing, selecting for editing, renaming, describing, adding/removing tracks, playing, and deleting playlists. The selected editing playlist is independent from the active playback playlist.
- The settings feature persists the selected system/light/dark theme through a repository rather than accessing SQLite from a widget.
- `statistics/` records playback-start, completion, and skip events for future history views and synchronization.
- `sqflite` is used for on-device SQLite, `path` builds storage paths, and `flutter_riverpod` provides application state. `material_ui` supplies the standalone Material widgets API and sets the mobile project's minimum Dart SDK to 3.13. `sqflite_common_ffi` is a development dependency for isolated SQLite tests on desktop.
- `file_picker` uses the platform file picker; selected content is copied to app-managed storage rather than relying on broad media-library permissions. `audio_metadata_reader` reads common audio tags without extracting embedded artwork.

### Mobile SQLite schema, version 1

The mobile app uses its own `skylight_mobile.db`; it does not open or modify the Python `songs.db`.

- `artists`, `albums`, and `tracks` store normalized catalogue entities with stable sync IDs. Tracks use an app-managed relative storage key and SHA-256 content fingerprint, not a local absolute path, as cross-device matching data.
- `playlists` and ordered `playlist_tracks` store playlist metadata and memberships; deleting a playlist never deletes its audio files.
- `queue_entries` stores the persistent ordered playback queue.
- `app_settings` stores device-local theme and installation identity, queue current index/position and repeat/shuffle modes, plus separate selected-for-editing and active-playback playlist IDs.
- `listening_events` stores append-only playback events with globally unique event IDs and track metadata snapshots.

Listening event IDs make merging history idempotent. The stable IDs, content hashes, and event snapshots prepare the model for phone/terminal synchronization but do not implement a transport.

Foreign keys are enabled when the connection opens. `AppDatabase.schemaVersion` and its version-by-version upgrade dispatcher are the migration boundary. Generated timestamps are UTC ISO-8601 strings. Playback sessions, lyrics, downloads, and audit events should be added with their feature migrations once their behaviors and retention rules are defined.

The Python `songs.db` has no cross-device IDs today: `allsongs.song_id` is an integer and history rows identify songs by `file_directory`. A future sync adapter must migrate or derive song identity using file content hashes, preserve legacy event types/timestamps, and define duplicate resolution. Select a transport and conflict policy before exposing sync.

### Remaining mobile work

Validate background playback, lock-screen/notification controls, interruptions, and process restoration on Android hardware. Lyrics, album browsing, detailed statistics, smart-queue scoring/cooldowns, and provider-based authorized imports remain unimplemented. Port queue scoring only after comparing the Python `SmartQueueEngine` behavior and tests; do not make `yt-dlp` a dependency of core playback.
