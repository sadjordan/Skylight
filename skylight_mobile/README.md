# Skylight Mobile

Android-first, local-first music player built with Flutter. This project is
kept separate from the existing Python CLI application.

## Current foundation

- Flutter navigation shell for Library, Queue, Playlists, and Settings.
- Centralized light and dark themes using the mobile colour palette.
- Riverpod for application state.
- Versioned SQLite database for the local catalogue and persisted settings.
- Theme preference that survives application restarts.
- User-selected audio import into app-managed storage, with metadata extraction,
  exact-content duplicate detection, and a library list.
- Case-insensitive and typo-tolerant title search with play-from-here actions.
- `just_audio` playback managed by `audio_service`, with a mini-player, queue
  view, seek controls, repeat/shuffle controls, audio-session configuration,
  and background-service declarations. Previous restarts the current track at
  three seconds; the queue stops at the end unless repeat-all is enabled.
- Persistent queue order, current item, saved playback position, repeat/shuffle
  modes, and active-playlist context. Restored playback stays paused until
  resumed.
- Playlist creation, listing, selection for editing, rename/description edits,
  track add/remove, playlist playback, and deletion. The selected editing
  playlist stays separate from the active playback playlist.
- Append-only listening events with stable event IDs and installation IDs.

Smart queue generation, album browsing, lyrics, detailed statistics, and
provider-based authorized imports are not implemented yet. Android service
behavior and queue restoration still need device validation.

## Phone and terminal sync target

The mobile app must eventually synchronize the song catalogue, audio files, and
listening history with the Python terminal player. Records must not use a device-local path as their cross-device identity. The
mobile schema therefore uses stable record IDs, a SHA-256 content fingerprint
for audio files, and deduplicatable IDs for append-only listening events. The
audio bytes are copied into app-managed storage; the database stores a relative
storage key.

The sync transport and conflict policy are still open decisions. The Python
database currently identifies songs by integer IDs and file paths, and its
listening log refers to file paths, so a migration/adapter will be required
before real synchronization can be enabled. No cloud service or automatic
network exposure is assumed.

## Development

The mobile project requires Dart 3.13 or newer.
Android builds also require the Android SDK command-line tools and JDK 21.
If Flutter selects a different Java installation, configure its JDK with
`flutter config --jdk-dir=<path>`.

```sh
flutter pub get
flutter analyze
flutter test
```
