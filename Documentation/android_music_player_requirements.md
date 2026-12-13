# Android Music Player --- Product & Technical Requirements

**Platform:** Android\
**UI framework:** Flutter (Dart)\
**Starting point:** Existing Python terminal-based music player\
**Document purpose:** Define the requirements, assess migration
feasibility, and identify technical, platform, and distribution risks
before implementation.

------------------------------------------------------------------------

## 1. Executive assessment

The application is feasible to build in Flutter for Android. Most of the
existing player functionality is conventional music-library, playback,
queue, playlist, metadata, lyrics, and statistics functionality.

The main qualification is YouTube audio extraction. `yt-dlp` is not a
dependable foundation for a consumer Android app that promises to
download arbitrary YouTube videos as MP3 files:

-   The documented Android installation route is through Termux, rather
    than a supported Flutter-native integration.
-   Embedding Python, `yt-dlp`, FFmpeg, and their dependencies inside a
    Flutter APK is possible only with significant integration and
    packaging work; it introduces ABI, binary-size, process, update, and
    maintenance concerns.
-   YouTube extraction behaviour changes over time. Current `yt-dlp`
    documentation describes Proof of Origin (PO) token requirements for
    some clients and formats, which can result in unavailable formats or
    HTTP 403 failures.
-   Browser-cookie extraction is not directly transferable to Android.
    App sandboxing prevents an app from freely reading another browser's
    private cookie store, and asking users to export cookies creates
    security and account-risk concerns.
-   YouTube's Terms of Service restrict downloading or otherwise using
    content except where expressly authorised by the service or the
    relevant rights holders. A technically working extractor does not
    establish permission to download or redistribute content.

**Recommendation:** Build the player around locally stored audio files
and a provider-independent download/import subsystem. Keep YouTube
extraction out of the core playback architecture. Before implementing
any YouTube download feature, establish that the intended use is
authorised and decide whether the app will be privately distributed or
submitted to an app store. Do not make arbitrary YouTube-to-MP3
downloading a release requirement.

### Feasibility summary

  --------------------------------------------------------------------------
  Area                    Feasibility             Notes
  ----------------------- ----------------------- --------------------------
  Local audio playback    High                    Use a Flutter audio engine
                                                  with Android
                                                  media-session/background
                                                  support.

  Playback controls       High                    Pause, next, previous,
                                                  repeat, random jump, and
                                                  seek are standard player
                                                  operations.

  Queue and queue history High                    Implement in Dart or port
                                                  the existing queue logic.

  Smart queue and scoring High, subject to        The existing
                          algorithm review        scoring/cooldown rules
                                                  need to be separated from
                                                  terminal UI code.

  Playlists and           High                    Local database-backed CRUD
  descriptions                                    and soft deletion.

  Album catalogue and     High                    Requires consistent
  ordered playback                                album/track metadata and
                                                  download-state tracking.

  Lyrics retrieval and    High to medium          Depends on the existing
  caching                                         provider/API terms,
                                                  availability, rate limits,
                                                  and matching quality.

  Library statistics and  High                    Requires reliable
  logs                                            playback-event definitions
                                                  and persistent storage.

  Duplicate detection     Medium                  Exact hashes are
                                                  straightforward;
                                                  near-title matching needs
                                                  normalisation and
                                                  thresholds.

  YouTube search and      Medium                  Depends on the selected
  metadata                                        permitted integration and
                                                  service behaviour.

  YouTube MP3 extraction  High risk / not         Platform integration,
  using `yt-dlp`          recommended as a core   extractor breakage,
                          requirement             token/cookie handling,
                                                  terms, and distribution
                                                  risks.

  QR display of source    High                    Generate a QR code from a
  link                                            stored source URL; no
                                                  terminal-specific
                                                  behaviour is needed.
  --------------------------------------------------------------------------

------------------------------------------------------------------------

## 2. Product scope

### 2.1 Primary product goal

Deliver an Android music player that preserves the useful behaviour of
the existing Python player while replacing terminal commands with an
intuitive mobile interface.

The app should: 1. Play audio files stored on the device. 2. Maintain a
persistent music library, playlists, albums, and playback queue. 3.
Support both static and smart dynamic queue modes. 4. Continue audio
playback when the app is backgrounded or the screen is locked. 5.
Retrieve, cache, display, and manage lyrics. 6. Track listening activity
and provide library statistics. 7. Support importing audio from sources
for which downloading is authorised. 8. Provide clear status, progress,
and error feedback for background work.

### 2.2 Proposed release scope

**MVP (first usable release)** - Local music discovery/import and
library indexing. - Playback screen and mini-player. - Background
playback, media notification, lock-screen controls, audio focus. -
Queue, next/previous, repeat, shuffle, and play-by-title. - Playlist
create/select/add/remove/switch/delete. - Album listing and ordered
playback for albums already in the library. - Basic song metadata and
playback statistics. - Lyrics display and manual lyrics lookup/cache. -
Persistent settings and database. - Error handling and basic logs.

**Follow-up release** - Smart queue scoring, cooldowns, and queue
regeneration. - Album search/import workflow and retry of failed
tracks. - Automatic background lyrics extraction and retry management. -
Advanced duplicate scanning. - Detailed listening/audit logs and richer
statistics. - QR sharing of source URLs. - Optional authorised
download-provider integrations.

**Explicitly not a baseline requirement** - Unrestricted extraction of
MP3 files from YouTube. - Importing cookies directly from Chrome or
another Android browser. - Guaranteed extraction from every YouTube URL,
region, account state, or video type.

------------------------------------------------------------------------

## 3. Functional requirements

Priority: **P0** = MVP / release blocker; **P1** = important follow-up;
**P2** = optional or later enhancement.

### 3.1 Playback

  ---------------------------------------------------------------------------------
  ID               Requirement                          Priority Acceptance
                                                                 criteria
  ---------------- ----------------------- --------------------- ------------------
  PB-01            Play and pause the                         P0 The UI,
                   current track.                                notification, and
                                                                 playback state
                                                                 remain
                                                                 synchronised.

  PB-02            Skip to the next track.                    P0 The next item
                                                                 follows the active
                                                                 queue mode and
                                                                 end-of-queue
                                                                 policy.

  PB-03            Return to the previous                     P0 Previous behaviour
                   track.                                        is deterministic
                                                                 (for example,
                                                                 restart current
                                                                 track after a
                                                                 configurable
                                                                 elapsed-time
                                                                 threshold,
                                                                 otherwise go to
                                                                 prior track).
                                                                 Define this
                                                                 explicitly.

  PB-04            Jump to a track by                         P0 Search supports
                   title or queue                                case-insensitive
                   position.                                     and fuzzy title
                                                                 matching;
                                                                 ambiguous matches
                                                                 are presented for
                                                                 selection.

  PB-05            Random jump forward by                     P1 The app selects a
                   a number of tracks.                           valid forward
                                                                 offset and handles
                                                                 queues too short
                                                                 to satisfy it.

  PB-06            Toggle                                     P0 Repeat state is
                   repeat-current-track.                         visible and
                                                                 survives the
                                                                 relevant app
                                                                 lifecycle
                                                                 transitions.

  PB-07            Seek within the current                    P0 Position and
                   track.                                        duration are
                                                                 displayed and
                                                                 seeking updates
                                                                 playback.

  PB-08            Display current track                      P0 Missing
                   metadata and artwork                          metadata/artwork
                   where available.                              uses a sensible
                                                                 fallback.

  PB-09            Handle audio                               P0 Playback pauses,
                   interruptions and audio                       ducks, or resumes
                   focus.                                        according to
                                                                 Android
                                                                 audio-focus and
                                                                 interruption
                                                                 behaviour.

  PB-10            Continue playback in                       P0 Playback continues
                   background and with                           with a persistent
                   screen locked.                                media notification
                                                                 and working
                                                                 controls.

  PB-11            Restore playback state                     P1 The app restores
                   after process                                 queue, current
                   recreation where                              item, and position
                   feasible.                                     according to
                                                                 documented resume
                                                                 rules.
  ---------------------------------------------------------------------------------

**Mobile interaction notes** - Use large touch targets for play/pause
and skip controls. - Provide a persistent mini-player on
library/playlist screens. - Include a full-screen Now Playing view with
artwork, title, artist, progress, queue access, and lyrics access. -
Provide accessible labels and adequate contrast. - Support
wired/Bluetooth headset media buttons through the Android media session.

### 3.2 Queue and playback context

  --------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ------------------
  QU-01            Display the                         P0 Queue order and
                   current track                          current item are
                   and upcoming                           clearly indicated.
                   queue.                                 

  QU-02            Display the                         P1 History reflects
                   previously                             actual playback
                   played track(s).                       transitions, not
                                                          merely queue
                                                          order.

  QU-03            Display the next                    P0 The result
                   track.                                 respects repeat,
                                                          shuffle, and
                                                          queue-mode rules.

  QU-04            Support static                      P0 Queue order
                   queue mode.                            remains unchanged
                                                          except for
                                                          explicit user
                                                          actions.

  QU-05            Support smart                       P1 Queue generation
                   dynamic queue                          uses the existing
                   mode.                                  scoring rules and
                                                          excludes or
                                                          down-ranks tracks
                                                          according to
                                                          cooldown policy.

  QU-06            Shuffle the                         P0 Shuffle preserves
                   queue.                                 the currently
                                                          playing track and
                                                          rearranges the
                                                          remaining eligible
                                                          tracks.

  QU-07            Regenerate a                        P1 A fresh queue is
                   smart queue.                           generated using
                                                          the active
                                                          playlist/library
                                                          and current
                                                          scoring state.

  QU-08            Display                             P1 The screen shows
                   smart-queue                            the defined
                   scores and                             scoring period
                   cooldowns.                             (currently 30
                                                          days), points, and
                                                          active cooldowns.

  QU-09            Add, remove, and                    P0 Changes take
                   reorder queue                          effect without
                   items.                                 corrupting the
                                                          current playback
                                                          position.

  QU-10            Define                              P0 The app clearly
                   end-of-queue                           specifies whether
                   behaviour.                             playback stops,
                                                          wraps, or
                                                          regenerates a
                                                          queue.
  --------------------------------------------------------------------------

**Important design decision:** Separate the concepts of *active
playlist*, *selected playlist for editing*, and *current playback
queue*. The terminal commands distinguish these concepts; the mobile app
must preserve that distinction to avoid accidental edits or playback
switches.

### 3.3 Playlists

  ------------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance criteria
  ---------------- ---------------- --------------------- ----------------------
  PL-01            List active                         P0 Deleted playlists are
                   playlists.                             excluded from the
                                                          normal list.

  PL-02            Create a                            P0 Name validation
                   playlist.                              prevents empty names
                                                          and handles duplicate
                                                          names.

  PL-03            Select a                            P0 The
                   playlist for                           selected-for-editing
                   editing.                               playlist is visibly
                                                          distinct from the
                                                          active playback
                                                          playlist.

  PL-04            Add a library                       P0 Duplicate-track policy
                   track to the                           is defined and
                   selected                               enforced.
                   playlist.                              

  PL-05            Remove a track                      P0 Removing a playlist
                   from the                               entry does not delete
                   selected                               the underlying audio
                   playlist.                              file.

  PL-06            Switch active                       P0 The app confirms or
                   playback to                            clearly communicates
                   another                                the resulting queue
                   playlist.                              replacement.

  PL-07            View playlist                       P1 Empty descriptions
                   description.                           have a suitable empty
                                                          state.

  PL-08            Add, replace, or                    P1 Editing is performed
                   append to a                            through a normal text
                   playlist                               editor with
                   description.                           save/cancel actions.

  PL-09            View playlist                       P1 Track count, duration,
                   metadata and                           creation date, and
                   statistics.                            available statistics
                                                          are displayed.

  PL-10            Soft-delete a                       P1 Playlist is hidden
                   playlist.                              from active lists but
                                                          can be restored or
                                                          permanently purged
                                                          according to a defined
                                                          retention policy.
  ------------------------------------------------------------------------------

### 3.4 Albums and album imports

  ----------------------------------------------------------------------------
  ID               Requirement                    Priority Acceptance criteria
  ---------------- ----------------- --------------------- -------------------
  AL-01            List saved                           P0 Albums are grouped
                   albums.                                 and searchable by
                                                           album/artist.

  AL-02            Play an album in                     P0 Playback follows
                   track order.                            the album's stored
                                                           track order.

  AL-03            View album                           P0 Missing track
                   metadata and                            numbers and
                   ordered                                 metadata are
                   tracklist.                              handled gracefully.

  AL-04            Search for an                        P1 Results identify
                   album and preview                       album and artist
                   its tracklist.                          clearly and allow
                                                           the user to review
                                                           tracks before
                                                           import.

  AL-05            Import/download                      P1 Each track has an
                   album tracks in                         individual status;
                   order from an                           failures do not
                   authorised                              silently corrupt
                   provider.                               album order.

  AL-06            Retry failed                         P1 Only
                   album tracks.                           failed/incomplete
                                                           tracks are retried
                                                           unless the user
                                                           chooses otherwise.

  AL-07            Detect incomplete                    P1 Re-importing does
                   or duplicate                            not create
                   album imports.                          uncontrolled
                                                           duplicate
                                                           album/track
                                                           records.
  ----------------------------------------------------------------------------

Album import should be implemented through a provider abstraction rather
than coupling album logic directly to YouTube or `yt-dlp`.

### 3.5 Search, import, and downloads

  ---------------------------------------------------------------------------------
  ID               Requirement                        Priority Acceptance criteria
  ---------------- --------------------- --------------------- --------------------
  DL-01            Search for tracks                        P1 Search results show
                   from supported                              title,
                   providers.                                  artist/channel,
                                                               duration, and
                                                               source.

  DL-02            Import audio from a                      P1 The app verifies
                   supported and                               that the resulting
                   authorised source.                          file is readable and
                                                               records its
                                                               provenance.

  DL-03            Download directly                        P1 The URL is validated
                   from a supported URL.                       and unsupported
                                                               sources produce a
                                                               clear error.

  DL-04            Display download                         P1 Progress and final
                   progress,                                   state remain visible
                   cancellation, and                           if the user
                   retry.                                      navigates away.

  DL-05            Persist download                         P1 Interrupted
                   state.                                      downloads can be
                                                               resumed or safely
                                                               restarted where
                                                               supported.

  DL-06            Convert/import audio                     P1 Conversion runs off
                   into a                                      the UI thread and
                   playback-compatible                         preserves metadata
                   format when                                 where possible.
                   permitted.                                  

  DL-07            Manage source                            P2 Credentials/tokens
                   authentication                              are stored using
                   securely.                                   platform-secure
                                                               storage and are
                                                               never written to
                                                               plain-text logs.

  DL-08            Show source and                          P1 Each imported item
                   rights/provenance                           records source
                   information.                                URL/provider and
                                                               import date.
  ---------------------------------------------------------------------------------

**Download design constraints** - Do not treat a URL as proof that the
user has permission to download its content. - Do not promise support
for all sites or all URLs. - Do not expose raw extractor errors as the
only user feedback; translate them into actionable categories. -
Downloads must be cancellable and must not block playback or the UI. -
Define storage limits, low-storage behaviour, and cleanup rules. - Keep
download-provider code isolated so providers can be replaced without
rewriting the library or player.

### 3.6 Lyrics

  -----------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance criteria
  ---------------- ---------------- --------------------- ---------------------
  LY-01            Display stored                      P0 Lyrics are linked to
                   lyrics for the                         a stable track record
                   current track.                         and remain available
                                                          offline once cached.

  LY-02            Manually fetch                      P0 The user can review
                   and save lyrics                        or confirm a match
                   for the current                        before saving if
                   track.                                 confidence is low.

  LY-03            Search for a                        P1 Search results
                   track and fetch                        distinguish title and
                   lyrics.                                artist to reduce
                                                          mismatches.

  LY-04            Display cached,                     P1 Counts reflect the
                   pending, and                           actual background-job
                   failed lyric                           state.
                   counts.                                

  LY-05            Enable, pause,                      P1 The user can control
                   or inspect                             background processing
                   automatic lyric                        and see its status.
                   extraction.                            

  LY-06            Retry failed                        P1 Retry
                   lyric retrieval.                       clears/re-evaluates
                                                          failure state without
                                                          creating duplicate
                                                          lyric records.

  LY-07            Re-match lyrics                     P1 The user can correct
                   for the current                        artist/title matching
                   track.                                 and choose the
                                                          correct result.

  LY-08            Cache lyrics and                    P0 Cached results are
                   provider                               reused subject to
                   metadata.                              provider terms and
                                                          any cache-expiry
                                                          policy.
  -----------------------------------------------------------------------------

**Lyrics considerations** - Keep the existing lyrics provider/API behind
a service interface. - Add request throttling, timeout handling, retries
with backoff, and provider error categorisation. - Store the matched
title/artist and provider/source identifier so incorrect matches can be
corrected. - Confirm the lyrics provider's display, storage, and
attribution terms before release. - Background lyric extraction should
use a bounded queue and should not compete excessively with playback or
downloads.

### 3.7 Library, metadata, duplicates, and statistics

  ---------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance criteria
  ---------------- ---------------- --------------------- -------------------
  LB-01            Index available                     P0 Supported files are
                   audio files.                           discovered without
                                                          repeatedly creating
                                                          duplicate records.

  LB-02            Display song                        P0 Title, artist,
                   metadata.                              album, duration,
                                                          file location, and
                                                          available tags are
                                                          shown.

  LB-03            Display                             P1 Event definitions
                   per-track play                         are documented and
                   and skip                               consistently
                   statistics.                            applied.

  LB-04            Show top played,                    P1 Results use a
                   most skipped,                          defined date range
                   and recently                           and tie-breaking
                   played tracks.                         rule.

  LB-05            Scan for exact                      P1 Hash-based
                   binary                                 comparison
                   duplicates.                            identifies
                                                          byte-identical
                                                          files.

  LB-06            Scan for                            P2 Normalised
                   near-title                             title/artist
                   duplicates.                            comparison provides
                                                          candidates; user
                                                          confirms before
                                                          deletion.

  LB-07            Show recent                         P1 Entries include
                   listening-log                          track, timestamp,
                   entries.                               and relevant
                                                          playback outcome.

  LB-08            Show recent                         P2 User
                   audit-log                              commands/actions
                   entries.                               are logged in a
                                                          privacy-conscious
                                                          way.

  LB-09            Refresh/rescan                      P0 Refresh does not
                   library and                            erase user
                   playback data.                         playlists, ratings,
                                                          or listening
                                                          history.

  LB-10            Export or back                      P2 Users can preserve
                   up user data.                          playlists,
                                                          settings, and
                                                          statistics
                                                          independently of
                                                          audio files.
  ---------------------------------------------------------------------------

**Statistics definitions to settle before implementation** - What
qualifies as a play: playback start, a minimum duration, or a percentage
of track duration? - What qualifies as a skip: any next action, or only
a skip before a threshold? - Does replaying the same track count as
another play? - Are statistics global, playlist-specific, or both? -
Does the 30-day smart-queue scoring period use a rolling window? - Are
deleted/missing files retained in historical statistics?

### 3.8 Source link and QR code

  -------------------------------------------------------------------------
  ID               Requirement                    Priority Acceptance
                                                           criteria
  ---------------- ----------------- --------------------- ----------------
  QR-01            Display a QR code                    P2 QR is generated
                   for the current                         only when a
                   track's source                          valid source URL
                   URL.                                    exists.

  QR-02            Allow                                P2 Android share
                   copying/sharing                         sheet and
                   the source URL.                         clipboard
                                                           actions work.
  -------------------------------------------------------------------------

A terminal QR renderer is not required on mobile. Use a QR-code
widget/package and native share functionality.

### 3.9 Settings, help, and diagnostics

  -------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- -----------------
  SY-01            Provide an                          P0 Users can
                   in-app                                 discover controls
                   help/settings                          without knowing
                   area.                                  terminal
                                                          commands.

  SY-02            Provide a                           P0 Refresh reports
                   library/player                         completion and
                   refresh action.                        any recoverable
                                                          errors.

  SY-03            Display app                         P1 Diagnostics can
                   version and                            be
                   diagnostic                             copied/exported
                   information.                           without exposing
                                                          secrets.

  SY-04            Provide clear                       P0 No screen is left
                   empty, loading,                        blank when data
                   offline, and                           is unavailable.
                   error states.                          

  SY-05            Provide privacy                     P1 Users can inspect
                   controls for                           and clear
                   logs and cached                        eligible local
                   data.                                  data.
  -------------------------------------------------------------------------

------------------------------------------------------------------------

## 4. Android and Flutter technical requirements

### 4.1 Recommended application architecture

Use a layered design so the existing Python behaviour can be ported
without coupling it to Flutter widgets.

  -----------------------------------------------------------------------
  Layer                               Responsibility
  ----------------------------------- -----------------------------------
  Presentation (Flutter UI)           Screens, navigation, touch
                                      interactions, visual state,
                                      accessibility.

  Application/state layer             Coordinates playback, queue,
                                      playlists, imports, lyrics, and
                                      settings.

  Domain layer                        Track, Album, Playlist, Queue,
                                      SmartQueueScorer, ListeningEvent,
                                      DownloadTask entities and business
                                      rules.

  Data layer                          Local database, file-system access,
                                      metadata extraction, API clients,
                                      repositories.

  Platform integration                Android media service, permissions,
                                      audio focus, notifications, file
                                      access, secure storage.
  -----------------------------------------------------------------------

Suggested feature modules: - `player` - `queue` - `library` -
`playlists` - `albums` - `downloads` - `lyrics` - `statistics` -
`settings` - `platform`

### 4.2 Playback engine and background service

Evaluate the Flutter packages: - `just_audio` for local audio
playback. - `audio_service` for advanced background playback, media
notification, lock-screen/headset controls, and queue integration. -
`audio_session` for audio focus and interruption handling.

For a feature-rich player with queue manipulation and custom playback
actions, `audio_service` with `just_audio` is a strong starting point.
Confirm current package compatibility and maintenance status during
implementation.

Android requirements: - Declare the appropriate media-playback
foreground-service type and permissions for the target Android SDK. -
Show a media notification while background playback is active. - Handle
Bluetooth/headset controls and audio focus. - Test lock-screen controls,
notification controls, incoming calls, audio-route changes, battery
restrictions, and process recreation. - Do not run long-running playback
in a normal Flutter UI isolate without the required service integration.

Android 14 and later require foreground services to declare an
appropriate service type. For media playback, this includes
`mediaPlayback` and the corresponding foreground-service permission.

### 4.3 Local storage and database

Use a local relational database (for example, SQLite through a
maintained Flutter database package) for structured player data.

Suggested entities/tables: - `Track` - `Album` - `Artist` (optional,
depending on metadata requirements) - `Playlist` - `PlaylistTrack` (join
table with ordering) - `QueueEntry` - `PlaybackSession` -
`ListeningEvent` - `Lyrics` - `DownloadTask` - `Source` -
`AppSettings` - `AuditEvent` (if audit logging is retained)

Store audio files in app-managed storage or an appropriate user-selected
media location. Store references/URIs rather than assuming every file
has a permanently accessible absolute path. Handle Android scoped
storage and user-granted access correctly.

Database requirements: - Schema versioning and migrations. -
Transactional updates for playlist and queue operations. - Foreign-key
integrity. - Indexes for title, artist, album, and lookup fields. -
Recovery behaviour when a file is moved, deleted, or becomes
inaccessible. - Backup/export strategy for user-created data.

### 4.4 Background work

Use a suitable Android-compatible background-work mechanism for tasks
such as album imports and lyric retrieval. Work should: - Persist task
state. - Support cancellation where practical. - Apply retry/backoff
policies. - Respect network availability and battery constraints. -
Avoid duplicate concurrent work for the same track. - Never block the
playback pipeline or main UI thread.

Do not assume Android will keep arbitrary background tasks alive
indefinitely. Separate continuous audio playback from deferrable
background jobs.

### 4.5 File formats and metadata

Define a tested set of supported audio formats (for example, MP3,
M4A/AAC, FLAC, WAV, and OGG) based on the selected playback engine and
Android device support.

Requirements: - Extract metadata and embedded artwork where available. -
Handle malformed tags and missing fields. - Normalise titles and artist
names for search without overwriting original metadata. - Preserve track
number/disc number for album ordering. - Avoid loading entire audio
files into memory for hashing or metadata operations.

### 4.6 Search and fuzzy matching

Reuse the existing fuzzy-matching behaviour if it is reliable, but
define: - Normalisation rules (case, punctuation, whitespace,
diacritics, featuring artists). - Match score thresholds. - Behaviour
when multiple results are close. - Whether queue-number selection is
supported in addition to title search. - A confirmation step before
destructive actions.

------------------------------------------------------------------------

## 5. `yt-dlp` feasibility and recommended approach

### 5.1 Can `yt-dlp` run on Android?

There is an Android usage route documented by the `yt-dlp` project
through Termux, where Python and optional FFmpeg are installed inside
the Termux environment. This demonstrates that Android devices can run
`yt-dlp` in a suitable Linux-like environment. It does **not** mean that
embedding it into a normal Flutter APK is a supported, turnkey
integration.

Potential implementation routes:

  ------------------------------------------------------------------------
  Route                    Assessment              Main issues
  ------------------------ ----------------------- -----------------------
  Require users to install Not suitable for a      Separate app/setup,
  Termux and run `yt-dlp`  polished integrated app permissions, file
  separately                                       hand-off, inconsistent
                                                   UX, Termux dependency.

  Bundle                   Technically possible    Native ABI builds,
  Python/`yt-dlp`/FFmpeg   but high complexity     Python runtime
  with the Android app                             integration, package
                                                   dependencies, APK size,
                                                   process lifecycle,
                                                   updates, debugging.

  Invoke a remote          Technically simpler for Server operating costs,
  extraction backend       the client, but not a   content rights/terms,
                           recommended workaround  account/IP risk,
                                                   security, maintenance,
                                                   and service-abuse
                                                   exposure.

  Use an authorised        Preferred where         Provider catalogue, API
  music/download provider  available               access, licensing,
                                                   offline-use
                                                   permissions, and
                                                   commercial terms.

  Support user-imported    Preferred baseline      User must already
  local audio files                                possess or obtain files
                                                   through an authorised
                                                   source.
  ------------------------------------------------------------------------

### 5.2 Reliability risks

`yt-dlp` is an actively maintained extractor, not a stable official
YouTube download API. Extraction can break when YouTube changes player
behaviour, client requirements, signatures, tokens, or access controls.

Current project documentation describes YouTube Proof of Origin (PO)
token requirements for some clients and formats. Depending on the client
and media request, missing tokens can result in HTTP 403 responses or
unavailable formats. The project also documents cookie-based workarounds
for some access scenarios and warns users about account risks and
excessive request rates.

Consequences for this app: - A version that works during development may
fail after a YouTube-side change. - App releases may need frequent
extractor/runtime updates. - Cookie handling is not equivalent to
desktop browser-cookie extraction. - Users may report failures that the
app cannot resolve locally. - A backend does not remove the rights or
terms-of-service issue.

### 5.3 Terms and distribution risk

YouTube's Terms of Service restrict downloading, reproducing, or
otherwise using content except where the service expressly authorises it
or the relevant rights holders grant permission. They also restrict
automated access and circumvention of service restrictions.

Therefore: - Do not market the app as a general YouTube MP3
downloader. - Do not build features whose purpose is to bypass access
controls, tokens, or other technical restrictions. - Do not assume that
personal use automatically grants permission under the platform's
terms. - Only enable downloading when the source/provider and the
specific content-use case permit it. - Review the terms of every
provider and the distribution platform's policies before release. -
Obtain qualified legal advice if the product's business model depends on
downloading from third-party platforms.

This is a product/legal risk as well as an engineering risk. A
successful technical proof of concept is not sufficient release
approval.

### 5.4 Recommended download subsystem

Define a provider-neutral interface, conceptually:

``` dart
abstract interface class AudioSourceProvider {
  Future<List<AudioSearchResult>> search(String query);

  Future<AudioImportResult> importAudio(
    AudioSource source,
    DownloadProgressCallback onProgress,
  );

  Future<bool> supports(AudioSource source);
}
```

The exact interface can be adjusted to the chosen providers. The
important requirement is that the player, library, album manager, and
queue do not depend directly on `yt-dlp`.

Each import should track: - Provider and source identifier. - Original
source URL, where permitted. - Track title/artist/album metadata. -
Import date. - Local file reference. - Format and duration. - Task
status: queued, running, completed, failed, cancelled. - Error category
and retry count. - Rights/authorisation basis where applicable.

**Recommendation:** For the first release, implement local file import
and playback. Add an authorised provider only after its API, licensing,
offline-use rights, and distribution conditions are confirmed. Keep
`yt-dlp` as an isolated experimental/private-use integration only if the
use case is lawful and permitted; do not make it a dependency of the
core app.

------------------------------------------------------------------------

## 6. Security, privacy, and reliability requirements

  -----------------------------------------------------------------------
  ID                                  Requirement
  ----------------------------------- -----------------------------------
  NFR-01                              Store credentials and tokens only
                                      in platform-secure storage.

  NFR-02                              Never log passwords, cookies,
                                      access tokens, or sensitive request
                                      headers.

  NFR-03                              Treat imported URLs, metadata, and
                                      downloaded files as untrusted
                                      input.

  NFR-04                              Validate file types and handle
                                      malformed media safely.

  NFR-05                              Provide clear permission
                                      explanations for media/file access.

  NFR-06                              Do not access another app's private
                                      storage or browser cookies.

  NFR-07                              Provide bounded retries and
                                      timeouts for network operations.

  NFR-08                              Ensure a failed lyrics/download
                                      task does not crash or stop
                                      playback.

  NFR-09                              Avoid unnecessary collection or
                                      transmission of listening history.

  NFR-10                              Provide a way to clear cached
                                      lyrics, logs, and other eligible
                                      app data.

  NFR-11                              Handle low storage, lost network,
                                      unavailable files, and database
                                      migration failures.

  NFR-12                              Keep user data consistent after app
                                      termination or device restart.
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 7. Non-functional requirements

### Performance

-   Playback controls should respond promptly and should not wait for
    network operations.
-   Scanning, hashing, metadata extraction, and fuzzy matching should
    not block the Flutter UI thread.
-   Queue changes should feel immediate for normal library sizes.
-   Lyrics and artwork should load asynchronously with cached fallbacks.
-   Define a target library size for performance testing (for example,
    10,000 tracks) and measure on representative Android hardware.

### Reliability

-   Playback should continue when the UI is backgrounded.
-   Queue and playlist changes should be persisted safely.
-   A failed import must not leave a track marked as fully downloaded.
-   Interrupted tasks should recover to a valid state.
-   The app should recover gracefully from missing or moved media files.

### Usability and accessibility

-   All terminal commands must have an equivalent discoverable UI action
    where that feature is retained.
-   Use touch-friendly controls and accessible semantics.
-   Provide clear feedback for long-running tasks.
-   Confirm destructive actions such as deleting a playlist or removing
    a local file.
-   Distinguish removing a track from a playlist, removing it from the
    queue, and deleting the underlying file.

### Compatibility

-   Define a minimum Android version and target SDK before development.
-   Test on physical devices from multiple Android vendors.
-   Test scoped storage, background execution, audio routing,
    notification permission behaviour where applicable, and Android
    power-management restrictions.
-   Verify all Flutter plugins against the selected Flutter/Dart and
    Android Gradle Plugin versions.

------------------------------------------------------------------------

## 8. Suggested mobile screens and navigation

1.  **Home / Library**
    -   Recently played, library search, playlists, albums, and library
        entry points.
2.  **Now Playing**
    -   Artwork, title/artist, progress, play/pause, previous/next,
        repeat, queue, lyrics.
3.  **Queue**
    -   Current/upcoming tracks, reorder/remove actions, static/smart
        mode, shuffle.
4.  **Playlists**
    -   Playlist list, create, edit, description, statistics,
        soft-delete.
5.  **Albums**
    -   Saved albums, ordered tracklist, album playback, import status.
6.  **Search / Import**
    -   Search supported providers, inspect results, import progress and
        errors.
7.  **Lyrics**
    -   Current lyrics, manual search/match, cache and background-task
        status.
8.  **Statistics**
    -   Top played, most skipped, recently played, listening history.
9.  **Settings**
    -   Playback, queue, storage, lyrics, privacy, diagnostics, help.

A mini-player should remain accessible from the main library-oriented
screens. The queue and Now Playing views should be reachable without
navigating through multiple settings layers.

------------------------------------------------------------------------

## 9. Migration strategy from Python

Do not attempt a line-by-line translation of the terminal application.
First separate reusable business logic from command parsing, terminal
rendering, and operating-system-specific code.

### Step 1 --- Audit the Python project

Document: - Current modules and dependencies. - Database schema and
persistence format. - Queue generation and scoring algorithm. - Cooldown
calculation and 30-day score rules. - Playlist/album data model. -
Lyrics provider and cache format. - Download and FFmpeg invocation. -
Listening and audit event definitions. - File naming and metadata
conventions.

### Step 2 --- Define shared behaviour

Write tests or examples for: - Next/previous behaviour at queue
boundaries. - Repeat and shuffle interaction. - Random-jump range. -
Fuzzy title matching. - Static versus smart queue generation. - Smart
score and cooldown calculations. - Playlist switching versus playlist
editing. - Album track ordering. - Play/skip statistics.

These become the behavioural contract for the Flutter implementation.

### Step 3 --- Build the Android playback foundation

Implement local file playback, background service, notification
controls, audio focus, and persistence before adding download
integrations.

### Step 4 --- Port core domain features

Implement library, queue, playlists, albums, lyrics, and statistics.
Port the smart queue only after its existing algorithm and data inputs
are documented.

### Step 5 --- Add import providers

Start with Android-supported local file import. Add provider
integrations only after confirming rights, API access, and reliability.

### Step 6 --- Validate and release

Run device testing, migration testing, performance tests,
privacy/security review, and distribution-policy review.

------------------------------------------------------------------------

## 10. Testing and acceptance plan

### Playback tests

-   Play, pause, seek, next, previous, repeat, shuffle, and random jump.
-   End-of-queue and one-track queue behaviour.
-   Background playback with screen off.
-   Notification and lock-screen controls.
-   Headset/Bluetooth controls.
-   Incoming call, navigation audio, and audio-focus interruptions.
-   Process termination and state restoration.

### Queue and playlist tests

-   Static queue order remains stable.
-   Shuffle does not unexpectedly replace the current track.
-   Smart queue respects scoring and cooldown rules.
-   Switching active playlist does not silently change the selected
    editing playlist.
-   Removing a playlist entry never deletes the audio file.
-   Soft-deleted playlists are handled consistently.

### Library and storage tests

-   Supported formats and malformed files.
-   Missing/moved files.
-   Duplicate exact files and near-title candidates.
-   Low-storage conditions.
-   Large-library scan performance.
-   Database upgrade and recovery.

### Lyrics and network tests

-   Cached lyrics offline.
-   No-match and multiple-match cases.
-   Provider timeout, rate limit, and server error.
-   Retry/backoff and background-task pause/resume.
-   Incorrect match correction.

### Download/import tests

-   Supported and unsupported sources.
-   Cancellation and retry.
-   Network interruption.
-   Corrupt/partial file cleanup.
-   Duplicate import detection.
-   Provenance metadata persistence.
-   Confirm that only authorised provider/content flows are enabled.

### Release acceptance

The MVP is acceptable when: 1. A user can import or select local audio
and play it reliably. 2. Playback continues in the background with
functioning system controls. 3. Queue and playlist operations persist
correctly. 4. The app can display and cache lyrics for supported tracks.
5. Core library metadata and playback state survive app restarts. 6.
Errors are understandable and do not crash playback. 7. No unsupported
or unauthorised YouTube extraction is represented as a guaranteed
feature.

------------------------------------------------------------------------

## 11. Decisions required before implementation

The following decisions materially affect architecture and scope:

1.  **Distribution:** Is this a personal/private APK, a closed test, or
    an app intended for Google Play?
2.  **Music source:** Will the library primarily consist of files
    already on the phone, files transferred by the user, or downloads
    from online providers?
3.  **YouTube requirement:** Is YouTube MP3 extraction essential, or can
    it be removed/replaced by authorised sources?
4.  **Python reuse:** Is the current Python player backed by a database,
    JSON files, or a directory of audio files and metadata?
5.  **Smart queue:** Should the existing scoring algorithm be preserved
    exactly, including its current 30-day scoring and cooldown
    behaviour?
6.  **Multi-device support:** Is Android the only target, or should the
    architecture leave room for iOS/desktop later?
7.  **Data migration:** Must existing playlists, lyrics cache, album
    records, and listening history migrate from the Python player?

------------------------------------------------------------------------

## 12. Final recommendation

Proceed with the Flutter Android application. The strongest approach is
to make it a **local-first music player with a provider-independent
import system**.

Prioritise: 1. Flutter UI and local library. 2. Reliable Android
background playback. 3. Queue, playlists, albums, and persistence. 4.
Lyrics and statistics. 5. Smart queue and advanced library tools. 6.
Authorised online search/import providers.

Treat `yt-dlp` as the largest unresolved risk, not as a routine
implementation detail. Its Android packaging and maintenance burden are
substantial, its YouTube extraction behaviour can change, and technical
access does not imply permission under YouTube's terms. Resolve the
rights and distribution questions before spending time embedding it.

------------------------------------------------------------------------

## 13. References

The following official project/platform documentation informed this
assessment. Re-check current versions and policies during
implementation.

1.  **yt-dlp --- Installation:** Android usage through Termux and
    installation guidance.\
    https://github.com/yt-dlp/yt-dlp/wiki/Installation
2.  **yt-dlp --- Extractors:** Current YouTube extractor notes, PO token
    behaviour, and cookie cautions.\
    https://github.com/yt-dlp/yt-dlp/wiki/Extractors
3.  **yt-dlp --- PO Token Guide:** Explanation of token requirements and
    affected YouTube clients/requests.\
    https://github.com/yt-dlp/yt-dlp/wiki/Po-Token-Guide
4.  **yt-dlp --- FAQ:** Cookie handling and troubleshooting guidance.\
    https://github.com/yt-dlp/yt-dlp/wiki/FAQ
5.  **YouTube Terms of Service:** Restrictions on downloading, automated
    access, and use of content.\
    https://www.youtube.com/t/terms
6.  **Flutter `audio_service` documentation:** Background audio, media
    notifications, lock-screen controls, and queue integration.\
    https://pub.dev/packages/audio_service
7.  **Flutter `just_audio` documentation:** Audio playback engine and
    integration with background-audio packages.\
    https://pub.dev/packages/just_audio
8.  **Android Developers --- Foreground service types:** Android 14+
    foreground-service type requirements, including media playback.\
    https://developer.android.com/about/versions/14/changes/fgs-types-required

*This document is a product and engineering assessment, not legal
advice. Provider terms and app-distribution policies should be reviewed
before release.*
