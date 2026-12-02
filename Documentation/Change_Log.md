## Version 0.1 Beginning of Versioning:
- Lyrics
    - Artist name and song name found via duck duck go search and using the format of the genius website title that is usually the first result returned.
    - Lyrics provided by lyrics.ovh, a free key-less API
    - Lyrics saved to db.
    - lyrics.ovh is often down

    - Final Flow: Duck duck go search --> song info retrieved --> lyrics.ovh request with song details --> lyrics stored to db

## Version 0.2 Playlist Rework:
- Playlists
    - Reimplemented playlists to no longer rely on a folder-based system and now uses a .db implementation with songs being saved in a string of their PKs.
    - Reworked main-loop to use references to the database instead of scanning the folder.
    - Added meta-fields to the .db, to be implemented in the future.
    - Ability to create, delete, modify (add or remove songs) playlists, and add a playlist description (edit yet to be implemented).
    - Implemented a universal playlist with PKs of all songs.

## Version 0.3 Architecture Refactor, Command Registry & QoL:
- Architecture & Command System
    - Split monolithic `The_Skylight.py` into the modular `skylight/` package (`config.py`, `cli_helpers.py`, `app.py`, `db/`, `audio/`, `services/`, `commands/`), keeping `The_Skylight.py` as a thin entry point.
    - Replaced the `if/elif` command loop with a decorator-based `CommandRegistry` supporting aliases, longest-trigger-first subcommand matching, and an auto-generated `help` command (`help`, `h`, `?`, and `help <command>` with examples).
- Lyrics Extraction
    - Added a keyless multi-provider fallback chain (`LRCLIB` --> `lyrics.ovh`) alongside filename normalization and DuckDuckGo/LRCLIB candidate lookup.
    - Added an auto-starting background `asyncio` worker (`LyricsWorker`) that prioritizes the active track/queue and backfills pending songs using `allsongs.error` tracking.
    - Added `lyrics status`, `lyrics auto [on | off]`, `lyrics retry`, and an interactive `lyrics reset` flow (up to 3 options or manual entry with confirmation).
- YouTube Query & Download Fixes
    - Added `node`/`deno` JS runtime detection, `VideosSearch` --> `yt-dlp` `ytsearch` fallback, multi-client `yt-dlp` retry strategies, and sanitized filename resolution via `prepare_filename()`.
    - Added safe error handling in `query` so failed downloads no longer crash the player.
- Playlists, Duplicates & Metadata
    - Fixed `music/` directory syncing (`sync_directory()`) and list-based `playlist_song` ID parsing/serialization.
    - Completed `playlist description -e` with replace, append, and `$EDITOR` editing modes.
    - Added duplication detection for pre-download YouTube video IDs/titles, playlist additions, and library-wide SHA-256 / near-title scanning (`duplicates`).
    - Wired existing metadata fields (`times_listened`, `times_skipped`, `last_listened_to`, `playlist_switched_to`, `playlist_songs_listened`, `playlist_last_accessed`, `artist_name`, `song_name`) using UTC (`%Y-%m-%d %H:%M:%S`), added metadata-aware song search, and added `info`, `stats top`, and `playlist info` commands.
- Database Logging
    - Added `listening_log` (`song`, `date_time`) and `audit_log` (`action`, `date_time`) tables in `songs.db`, plus `logs listening` and `logs audit` commands.
- Testing, Tooling & Documentation
    - Added unit tests under `tests/` covering command dispatch, repositories/logs, playback/search helpers, keyless lyrics fallback/reset, duplicate detection, and downloader resilience.
    - Added `Documentation/ARCHITECTURE.md` and `AGENTS.md`, reorganized documentation under `Documentation/`, and updated `requirements.txt`.