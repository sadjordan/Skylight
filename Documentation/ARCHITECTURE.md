# Skylight Architecture & Developer Reference

> **Purpose:** Reference documentation for contributors and LLMs describing the package layout, module responsibilities, Command Registry architecture, database schema, and known bugs preserved during the v0.3 refactor.

---

## 1. Directory & File Structure

```text
Skylight/
├── The_Skylight.py                  # Root entry point (thin wrapper calling skylight.app.main)
├── music_player.sh                  # Shell launcher invoking The_Skylight.py
├── ARCHITECTURE.md                  # This file: architecture, responsibilities, and bug log
├── Documentation.md                 # Version 0.1–0.2 historical design notes
├── README.md                        # Feature list, roadmap, and notes
├── requirements.txt                 # Python dependencies
├── songs.db                         # SQLite database (allsongs & playlist tables)
├── music/                           # Local MP3 audio storage directory
├── skylight/
│   ├── __init__.py                  # Package marker
│   ├── config.py                    # Static AppConfig & mutable PlayerState dataclasses
│   ├── app.py                       # SkylightApp composition root & asyncio loop
│   ├── db/
│   │   ├── __init__.py              # Exports Database, SongRepository, PlaylistRepository
│   │   ├── database.py              # SQLite connection context manager & schema setup
│   │   ├── song_repository.py       # allsongs CRUD, music/ scan, lyrics/metadata queries
│   │   └── playlist_repository.py   # playlist CRUD, ordering, active selection state
│   ├── audio/
│   │   ├── __init__.py              # Exports MusicPlayer
│   │   └── player.py                # pygame.mixer playback loop & queue controls
│   ├── services/
│   │   ├── __init__.py              # Package marker
│   │   ├── search.py                # RapidFuzz fuzzy search & queue index resolution
│   │   ├── downloader.py            # YouTube search (VideosSearch) & yt-dlp MP3 download
│   │   ├── lyrics.py                # DuckDuckGo/Genius metadata & lyrics.ovh client
│   │   └── qrcode_service.py        # Terminal ASCII QR rendering
│   └── commands/
│       ├── __init__.py              # Exports CommandRegistry, CommandSpec, CommandContext, build_default_registry
│       ├── registry.py              # Command matching, dispatch, and auto-generated `help`
│       ├── playback_commands.py     # Playback & queue-inspection commands
│       ├── playlist_commands.py     # Playlist management commands
│       ├── media_commands.py        # YouTube query/download, lyrics, and QR link commands
│       └── system_commands.py       # help, reload, quit, and hidden debug/legacy commands
└── tests/
    ├── __init__.py                  # Test package marker
    ├── test_registry.py             # Unit tests for CommandRegistry & help formatting
    ├── test_repositories.py         # Unit tests for Database & repositories (temp SQLite)
    └── test_player_and_search.py    # Unit tests for MusicPlayer & fuzzy search helpers
```

---

## 2. File & Module Responsibilities

### Root & Composition
- **[The_Skylight.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/The_Skylight.py)**: Canonical CLI entry point. Imports and executes `skylight.app.main()`. Contains no business logic.
- **[skylight/app.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/app.py)**: Composition root (`SkylightApp`). Instantiates `AppConfig`, `PlayerState`, `Database`, repositories, services, `MusicPlayer`, and `CommandRegistry`; runs `asyncio.gather(player.run_loop(), user_controls())` across reloads.
- **[skylight/config.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/config.py)**: Defines immutable `AppConfig` (paths, default playlist name, search engine URL, fuzzy threshold) and mutable `PlayerState` (queue dict, current index, flags for `paused`, `repeat`, `reload`, `debug`).

### Database Layer (`skylight/db/`)
- **[skylight/db/database.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/database.py)**: Owns `Database`, providing the `connect()` context manager, idempotent `initialize()` schema creation (`allsongs` and `playlist`), and legacy `ensure_playlist_deleted_column()`. Contains no SQL queries for specific features.
- **[skylight/db/song_repository.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/song_repository.py)**: Owns `SongRepository` for all `allsongs` table reads/writes: directory sync check, adding downloaded tracks (and linking to the default playlist), storing/fetching lyrics and artist/song metadata, and looking up `song_id` or `downloaded_from` URLs.
- **[skylight/db/playlist_repository.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/playlist_repository.py)**: Owns `PlaylistRepository` for all `playlist` table operations and `selected_playlist` editing state: creating/listing/soft-deleting playlists, ensuring the `default` universal playlist, adding/removing song IDs, updating/reading descriptions, and resolving ordered song paths for playback.

### Audio Layer (`skylight/audio/`)
- **[skylight/audio/player.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/audio/player.py)**: Owns `MusicPlayer`. Wraps `pygame.mixer` calls, populates the queue from `PlaylistRepository`, runs the async playback polling loop, and implements queue navigation (`toggle_pause`, `skip_next`, `skip_previous`, `random_skip`, `toggle_repeat`, `shuffle_queue`, `play_by_query`, `print_*`, `request_reload`, `stop_music`).

### Services (`skylight/services/`)
- **[skylight/services/search.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/search.py)**: Pure helper functions `search_query()`, `search_song()`, and `song_from_index()` powered by `rapidfuzz`.
- **[skylight/services/downloader.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/downloader.py)**: Owns `YouTubeDownloader`. Searches YouTube via `youtubesearchpython.VideosSearch`, downloads MP3s via `yt_dlp`, and registers downloaded tracks via `SongRepository`.
- **[skylight/services/lyrics.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/lyrics.py)**: Owns `LyricsService`. Queries DuckDuckGo for Genius titles, extracts artist/song metadata, fetches lyrics from `api.lyrics.ovh`, and reads/writes lyrics through `SongRepository`.
- **[skylight/services/qrcode_service.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/qrcode_service.py)**: Renders terminal ASCII QR codes via `qrcode`.

### Command Registry & Handlers (`skylight/commands/`)
- **[skylight/commands/registry.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/registry.py)**: Defines `CommandSpec`, `CommandContext`, and `CommandRegistry`. Supports decorator registration (`@registry.command(...)`), duplicate-trigger validation, longest-trigger-first matching, async/sync handler dispatch, and automatic `help` / `help <topic>` formatting.
- **[skylight/commands/__init__.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/__init__.py)**: Exposes `build_default_registry()` which wires all command modules together.
- **[skylight/commands/playback_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/playback_commands.py)**: Registers playback and queue-inspection commands (`pause`/` `/`k`, `next`/`l`, `prev`/`j`, `random`/`R`, `repeat`/`r`, `play`, `upnext`/`>`, `previous`/`<`, `now`/`n`, `queue`/`q`, `shuffle`/`s`).
- **[skylight/commands/playlist_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/playlist_commands.py)**: Registers `playlist` and its subcommands (`create`, `select`, `add`, `remove`, `switch`, `description`, `description -e`, `delete`).
- **[skylight/commands/media_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/media_commands.py)**: Registers `query`, `download`, `lyrics`, `lyrics -c`, `lyrics search`, and `link -c -qr`.
- **[skylight/commands/system_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/system_commands.py)**: Registers `help` (`h`, `?`), `reload`, `quit` (`Q`), and hidden legacy/debug triggers (`num_songs`, `count`, `song_dict`, `test`, `test2`, `Caddy and a Sunflower`).

---

## 3. Command Registry Architecture

1. **Adding a new command** requires no edits to a central `if/elif` block:
   - Add a handler function inside the appropriate `register_*_commands(registry)` function (or a new module registered in `build_default_registry()`).
   - Decorate it with `@registry.command(name=..., aliases=..., usage=..., description=..., category=..., accepts_args=...)`.
2. **Matching order**:
   - Single space (`" "`) is matched before stripping whitespace so Space + Enter continues to toggle pause.
   - All other triggers are matched longest-trigger-first so multi-word subcommands (e.g. `playlist description -e`, `lyrics search`) always take precedence over shorter prefixes (`playlist`, `lyrics`).
3. **Auto-generated help**:
   - Typing `help`, `h`, or `?` groups all non-hidden `CommandSpec` entries by `category`.
   - Typing `help <command>` displays matching commands or subcommand groups (e.g., `help playlist`).

---

## 4. Database Schema (`songs.db`)

- **`allsongs`**: `song_id` (PK), `file_directory`, `lyrics`, `artist_name`, `song_name`, `error`, `downloaded_from`, `times_listened`, `times_skipped`, `last_listened_to`
- **`playlist`**: `playlist_id` (PK), `playlist_name`, `playlist_song` (comma-delimited `song_id`s with trailing comma), `playlist_description`, `playlist_created_on`, `playlist_switched_to`, `playlist_songs_listened`, `playlist_last_accessed`, `deleted`

---

## 5. Known Bugs & Technical Debt (Preserved Intentionally in v0.3)

These pre-existing issues from the original single-file implementation were intentionally preserved to keep runtime behavior unchanged during refactoring, and are queued for future fixes:

1. **`SongRepository.database_check()` ([song_repository.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/song_repository.py))**:
   - Iterates `range(num_songs)` before `num_songs` is populated (`0` at startup), so new `.mp3` files dropped directly into `music/` are never scanned or inserted.
   - Checks `if file_directory not in db_file_list:` and passes `file_directory` (the entire `list` of paths) to SQLite instead of iterating over individual file paths.
2. **`PlaylistRepository.delete_song()` ([playlist_repository.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/playlist_repository.py))**:
   - Uses `playlist_songs.replace(f",{song_pk},", ",")`, which cannot delete the first song ID in `playlist_song` because there is no leading comma.
   - Catches lookup failure with `except Exception:`, prints `"Song not found in playlist"`, and continues with `song_pk = ""` instead of returning early.
3. **`PlaylistRepository.add_playlist_description()` ([playlist_repository.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/playlist_repository.py))**:
   - `if editing_question.lower() == "yes" or "y":` is always truthy because `"y"` is a non-empty string, forcing `"Editing feature in development"` whenever a description already exists.
   - `if confirmation.lower == "yes" or "y":` omits parentheses on `.lower` and uses `or "y"`, so it always evaluates truthy regardless of user input.
4. **`PlaylistRepository.delete_playlist()` ([playlist_repository.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/db/playlist_repository.py))**:
   - `if confirmation.lower() not in ("yes" or "y"):` evaluates `("yes" or "y")` to `"yes"`, causing `"y"` to pass and substring checks like `"es"` to match instead of checking `("yes", "y")`.
5. **Empty playlist / missing DB row handling (`playlist_repository.py`, `song_repository.py`, `player.py`)**:
   - `get_playlist_song_paths()` assumes `playlist_song` is a non-empty comma-terminated string; an empty or `None` playlist causes `AttributeError` or `sqlite3.OperationalError` on `VALUES `.
   - `MusicPlayer.run_loop()` executes `count % num_songs`, which raises `ZeroDivisionError` if `num_songs == 0`.
   - `find_song_id_from_name()` and `find_download_link_from_pk()` index `fetchall()[0][0]` without guarding empty results.
6. **Queue index & shuffle edge cases ([player.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/audio/player.py), [playlist_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/playlist_commands.py))**:
   - `shuffle_queue()` accesses `song_dict[1]`, which raises `KeyError` when a playlist has 0 or 1 song.
   - `playlist remove` index calculation has the `count != 0` offset workaround noted in [README.md](file:///Users/jordan/Desktop/Live_Projects/Skylight/README.md).
   - `play_by_query()` sets `state.count = i - 1` (which can briefly be `-1` before the playback loop advances `count += 1`).
7. **YouTube download & lyrics extraction edge cases ([downloader.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/downloader.py), [lyrics.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/services/lyrics.py), [media_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/media_commands.py))**:
   - `cmd_query` assumes `results["result"]` is non-empty and prints `"To select a video for download, use query [list position]"` inside the `for` loop for every result.
   - `download_audio_and_register()` builds `file_path` from the raw video title, which can diverge from the sanitized filename `yt_dlp` saves on disk.
   - `song_name_artist_extraction()` calls `.replace(...)` and `.split("-")` on `search_web()` without checking for `None` or missing `"-"`.
8. **Process termination ([system_commands.py](file:///Users/jordan/Desktop/Live_Projects/Skylight/skylight/commands/system_commands.py))**:
   - `cmd_quit` uses `os._exit(0)` instead of cleanly cancelling the `asyncio` tasks and closing resources.
9. **Local `.venv` runtime note**:
   - In the current Python 3.14.2 `.venv`, `pygame.mixer` is unavailable (`NotImplementedError: mixer module not available`), so audio playback requires either a Python version/pygame wheel with `SDL_mixer` support or an updated audio backend.

