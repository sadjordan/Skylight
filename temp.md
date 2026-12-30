I’ll compare the requirements against the mobile app’s implemented screens and documented gaps, then summarize what remains without treating build/tooling tasks as product features.

The app is a **foundation, not yet MVP-complete**. It already supports user-selected audio import, basic metadata and exact-file duplicate detection, playback with a mini-player and seek controls, a view of the current in-memory queue, theme persistence, and recording listening events. The database has playlist and queue tables, but that alone doesn’t mean their features are implemented.

### Remaining MVP features (P0)

- **Library:** Search, a proper refresh/rescan workflow, broader metadata display, and album artwork. Currently, tracks are added through the file picker.
- **Playback:** User-facing repeat and shuffle controls; search/play by title; predictable previous-track behavior; and a defined end-of-queue policy.
- **Queue:** Add, remove, and reorder tracks; persist and restore the queue; and keep the selected playlist for editing separate from the playlist being played.
- **Playlists:** Create, list, select, edit, switch, and delete playlists. The current Playlists screen is a placeholder.
- **Albums:** Browse saved albums, view ordered tracklists, and play an album in order.
- **Lyrics:** Display, look up, and cache lyrics. No lyrics feature is implemented yet.
- **Statistics and settings:** Show listening history and basic statistics; add the required help and refresh actions. Settings currently cover theme only.
- **Device acceptance:** Verify background playback, notifications/lock-screen and headset controls, audio interruptions, and recovery on the phone. The APK builds, but these behaviors still need device testing.

### Follow-up features (P1/P2)

- Smart queues, scoring, cooldowns, and regeneration.
- Authorized provider search/import/download workflows, with progress, cancellation, retry, and provenance. Unrestricted YouTube extraction is explicitly *not* a baseline requirement.
- Album search/import and retry for failed tracks.
- Automatic lyrics processing and management, richer statistics and logs, playlist descriptions/metadata, and advanced duplicate scanning.
- Optional QR sharing, data export/backup, and other P2 enhancements.

Separately, your later phone/terminal sync requirement is still outstanding: there’s no sync transport or Python-side adapter yet, and identity mapping and conflict rules still need decisions.

The priorities and acceptance details are in `android_music_player_requirements.md`; the current implementation summary is in `skylight_mobile/README.md`.