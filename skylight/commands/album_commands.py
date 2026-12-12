"""Album querying, ordered downloading, and playback command handlers."""

from __future__ import annotations

from skylight.cli_helpers import prompt_yes_no
from skylight.commands.registry import CommandContext, CommandRegistry
from skylight.services.album_service import (
    AlbumTrack,
    deserialize_album_tracks,
    serialize_album_tracks,
)
from skylight.services.downloader import YouTubeAuthenticationRequiredError


def _download_album_tracks(
    ctx: CommandContext, tracks: list[AlbumTrack]
) -> tuple[list[str], list[tuple[int, str]], bool]:
    """Download tracks not already in the library and return failures/auth state."""
    song_ids: list[str] = []
    failed_tracks: list[tuple[int, str]] = []
    authentication_required = False

    for track_index, track in enumerate(tracks):
        existing = ctx.song_repo.find_existing_song_by_artist_title(
            track.artist_name, track.song_name
        )
        if existing is not None:
            print(
                f"  [{track.track_number}/{len(tracks)}] Already in library: "
                f"{existing.file_directory}"
            )
            song_ids.append(str(existing.song_id))
            continue

        candidates = ctx.album_service.rank_track_candidates(
            track, ctx.downloader.search_videos
        )
        downloaded_id: str | None = None
        for candidate in candidates:
            print(
                f"  [{track.track_number}/{len(tracks)}] Downloading "
                f"({candidate.tier}): {candidate.title}"
            )
            try:
                downloaded_id = ctx.downloader.download_album_track(
                    candidate.link, track.artist_name, track.song_name
                )
                break
            except YouTubeAuthenticationRequiredError as exc:
                print(f"    Authentication required: {exc}")
                failed_tracks.extend(
                    (pending.track_number, pending.song_name)
                    for pending in tracks[track_index:]
                )
                authentication_required = True
                break
            except Exception as exc:
                print(f"    Candidate failed ({exc}); trying next...")

        if authentication_required:
            break
        if downloaded_id is not None:
            song_ids.append(downloaded_id)
        else:
            print(
                f"  [{track.track_number}/{len(tracks)}] Failed to download: "
                f"{track.song_name}"
            )
            failed_tracks.append((track.track_number, track.song_name))

    return song_ids, failed_tracks, authentication_required


def _print_failed_album_tracks(
    failed_tracks: list[tuple[int, str]], authentication_required: bool
) -> None:
    if failed_tracks:
        print("Tracks that failed to download:")
        for number, name in failed_tracks:
            print(f"  {number}. {name}")
    if authentication_required:
        print(
            "Album download paused. After enabling browser cookies, run "
            "`album retry <album name>` to resume."
        )


def register_album_commands(registry: CommandRegistry) -> None:
    """Register ``query album`` and ``album`` playback/inspection commands."""

    @registry.command(
        name="query album",
        usage="query album <album [by artist]>",
        description="Search for an album, preview its tracklist, and download in order.",
        examples=(
            "query album Florescence by Maisie Peters",
            "query album Olivia Rodrigo SOUR",
        ),
        category="Albums",
        accepts_args=True,
    )
    def cmd_query_album(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: query album <album [by artist]>")
            return
        if ctx.album_service is None:
            print("Album service unavailable.")
            return

        albums = ctx.album_service.search_albums(args, limit=10)
        if not albums:
            print("No albums found.")
            return

        selected = albums[0]
        count_label = f"{selected.track_count} tracks" if selected.track_count else "unknown tracks"
        print("Top album result:")
        print(
            f"  {selected.album_name} — {selected.artist_name} "
            f"({count_label}) [{selected.source}]"
        )

        response = input(
            "Would you like to view/download this album? "
            "(For more results use query more)\n"
        )
        while response.startswith("query ") or response.isdigit():
            if response == "query more":
                for idx, alb in enumerate(albums, start=1):
                    c_lbl = (
                        f"{alb.track_count} tracks"
                        if alb.track_count
                        else "unknown tracks"
                    )
                    print(
                        f"  {idx}. {alb.album_name} — {alb.artist_name} "
                        f"({c_lbl}) [{alb.source}]"
                    )
                print("To select an album, enter [list position]")
            elif response.startswith("query "):
                print("Unknown command, please enter a valid command")
            elif response.isdigit():
                pos = int(response) - 1
                if 0 <= pos < len(albums):
                    selected = albums[pos]
                else:
                    print(f"Please select a number between 1 and {len(albums)}.")

            response = input(
                "Would you like to view/download the selected album "
                f"({selected.album_name} — {selected.artist_name})?\n"
            )

        if response.strip().lower() not in ("yes", "y"):
            print("Operation cancelled")
            return

        tracks = ctx.album_service.fetch_album_tracks(selected)
        if not tracks:
            print("Unable to retrieve tracklist for this album.")
            return

        print(f"\nTracklist for {selected.album_name} — {selected.artist_name}:")
        for track in tracks:
            print(f"  {track.track_number}. {track.artist_name} - {track.song_name}")

        if not prompt_yes_no(
            f"\nDownload {len(tracks)} track(s) and save album "
            f"'{selected.album_name}'? (yes/no)\n"
        ):
            print("Operation cancelled")
            return

        album_song_ids, failed_tracks, authentication_required = (
            _download_album_tracks(ctx, tracks)
        )
        tracks_json = serialize_album_tracks(tracks)
        ctx.playlist_repo.create_album(
            selected.album_name,
            selected.artist_name,
            album_song_ids,
            album_download_error=bool(failed_tracks),
            album_tracks_json=tracks_json,
        )
        _print_failed_album_tracks(failed_tracks, authentication_required)
        if not album_song_ids:
            print("No tracks were downloaded; album was saved for retry.")
        elif failed_tracks:
            print(
                f"Album is incomplete. Use `album retry {selected.album_name}` "
                "to retry the missing tracks."
            )

    @registry.command(
        name="album retry",
        usage="album retry <album name>",
        description="Retry tracks that failed during a saved album download.",
        examples=("album retry Florescence",),
        category="Albums",
        accepts_args=True,
    )
    def cmd_album_retry(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: album retry <album name>")
            return
        if ctx.album_service is None:
            print("Album service unavailable.")
            return

        album_name = ctx.playlist_repo.album_search(args)
        if not album_name:
            print(f"No saved album found matching '{args}'.")
            return
        info = ctx.playlist_repo.get_playlist_info(
            album_name, playlist_type="album"
        )
        if info is None:
            print(f"Album '{album_name}' not found.")
            return

        tracks = deserialize_album_tracks(info.album_tracks_json)
        tracks_json_to_save: str | None = None
        if not tracks:
            query = album_name
            known_artist = info.artist_name
            if known_artist and known_artist.casefold() != "unknown artist":
                query = f"{album_name} by {known_artist}"
            candidates = ctx.album_service.search_albums(query, limit=10)
            matching_albums = [
                candidate
                for candidate in candidates
                if candidate.album_name.strip().casefold()
                == album_name.strip().casefold()
                and (
                    not known_artist
                    or known_artist.casefold() == "unknown artist"
                    or candidate.artist_name.strip().casefold()
                    == known_artist.strip().casefold()
                )
            ]
            if not matching_albums:
                print(
                    f"Could not find the original album metadata for '{album_name}'; "
                    "the retry status is unchanged."
                )
                return

            tracks = ctx.album_service.fetch_album_tracks(matching_albums[0])
            if not tracks:
                print(
                    f"Could not retrieve the tracklist for '{album_name}'; "
                    "the retry status is unchanged."
                )
                return
            tracks_json_to_save = serialize_album_tracks(tracks)

        action = (
            "Retrying failed tracks for"
            if info.album_download_error
            else "Checking for missing tracks in"
        )
        print(f"{action} {album_name} — {info.artist_name}:")
        song_ids, failed_tracks, authentication_required = (
            _download_album_tracks(ctx, tracks)
        )
        ctx.playlist_repo.create_album(
            album_name,
            info.artist_name,
            song_ids,
            album_download_error=bool(failed_tracks),
            album_tracks_json=tracks_json_to_save,
        )
        _print_failed_album_tracks(failed_tracks, authentication_required)
        if failed_tracks:
            print(
                f"Album '{album_name}' is still incomplete. "
                f"Run `album retry {album_name}` again later."
            )
        else:
            print(f"Album '{album_name}' is complete.")

    @registry.command(
        name="album",
        usage="album",
        description="List all saved albums.",
        category="Albums",
    )
    def cmd_album_list(ctx: CommandContext, _args: str) -> None:
        albums = ctx.playlist_repo.album_list()
        if not albums:
            print("No albums saved yet. Use 'query album <name>' to download one.")
            return
        print("\n— Saved Albums —")
        for idx, (name, artist) in enumerate(albums, start=1):
            artist_label = f" — {artist}" if artist else ""
            print(f"  {idx}. {name}{artist_label}")

    @registry.command(
        name="album play",
        usage="album play <name>",
        description="Play a saved album in track order (fuzzy-matched by name).",
        examples=("album play SOUR", "album play Black Holes"),
        category="Albums",
        accepts_args=True,
    )
    def cmd_album_play(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: album play <name>")
            return
        match = ctx.playlist_repo.album_search(args)
        if not match:
            print("Unable to find album")
            return
        if (
            match == ctx.state.playlist
            and ctx.state.playlist_type == "album"
        ):
            print("You are already listening to this album!")
            return
        ctx.player.record_playlist_switch_skip()
        ctx.state.playlist = match
        ctx.state.playlist_type = "album"
        ctx.player.request_reload()
        ctx.should_break_input_loop = True

    @registry.command(
        name="album info",
        usage="album info <name>",
        description="Show metadata and ordered tracklist for a saved album.",
        examples=("album info SOUR",),
        category="Albums",
        accepts_args=True,
    )
    def cmd_album_info(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: album info <name>")
            return
        match = ctx.playlist_repo.album_search(args)
        if not match:
            print("Unable to find album")
            return
        info = ctx.playlist_repo.get_playlist_info(match, playlist_type="album")
        if info is None:
            print(f"Album '{match}' not found.")
            return
        tracks = ctx.playlist_repo.get_playlist_song_paths(
            match, playlist_type="album"
        )
        print(f"\n— Album Info: {info.playlist_name} —")
        print(f"  Artist:         {info.artist_name or 'Unknown'}")
        print(f"  Tracks:         {info.song_count}")
        print(f"  Created (UTC):  {info.created_on}")
        print(f"  Last Accessed:  {info.last_accessed or 'Never'}")
        print(f"  Songs Listened: {info.songs_listened}")
        download_status = (
            f"Incomplete (run 'album retry {match}')"
            if info.album_download_error
            else "Complete"
        )
        print(f"  Download Status: {download_status}")
        if tracks:
            print("  Tracklist:")
            for idx, path in enumerate(tracks, start=1):
                print(f"    {idx}. {path}")
