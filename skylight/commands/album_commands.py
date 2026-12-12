"""Album querying, ordered downloading, and playback command handlers."""

from __future__ import annotations

from skylight.cli_helpers import prompt_yes_no
from skylight.commands.registry import CommandContext, CommandRegistry


def register_album_commands(registry: CommandRegistry) -> None:
    """Register ``query album`` and ``album`` playback/inspection commands."""

    @registry.command(
        name="query album",
        usage="query album <artist / album>",
        description="Search for an album, preview its tracklist, and download in order.",
        examples=("query album Olivia Rodrigo SOUR", "query album Muse Black Holes"),
        category="Albums",
        accepts_args=True,
    )
    def cmd_query_album(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: query album <artist / album>")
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

        album_song_ids: list[str] = []
        failed_tracks: list[tuple[int, str]] = []

        for track in tracks:
            existing = ctx.song_repo.find_existing_song_by_artist_title(
                track.artist_name, track.song_name
            )
            if existing is not None:
                print(
                    f"  [{track.track_number}/{len(tracks)}] Already in library: "
                    f"{existing.file_directory}"
                )
                album_song_ids.append(str(existing.song_id))
                continue

            candidates = ctx.album_service.rank_track_candidates(
                track, ctx.downloader.search_videos
            )
            downloaded_id: str | None = None
            for cand in candidates:
                print(
                    f"  [{track.track_number}/{len(tracks)}] Downloading "
                    f"({cand.tier}): {cand.title}"
                )
                try:
                    downloaded_id = ctx.downloader.download_album_track(
                        cand.link, track.artist_name, track.song_name
                    )
                    break
                except Exception as exc:
                    print(f"    Candidate failed ({exc}); trying next...")

            if downloaded_id is not None:
                album_song_ids.append(downloaded_id)
            else:
                print(
                    f"  [{track.track_number}/{len(tracks)}] Failed to download: "
                    f"{track.song_name}"
                )
                failed_tracks.append((track.track_number, track.song_name))

        if not album_song_ids:
            print("No tracks were downloaded; album was not saved.")
            return

        ctx.playlist_repo.create_album(
            selected.album_name, selected.artist_name, album_song_ids
        )
        if failed_tracks:
            print("Tracks that failed to download:")
            for num, name in failed_tracks:
                print(f"  {num}. {name}")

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
        if tracks:
            print("  Tracklist:")
            for idx, path in enumerate(tracks, start=1):
                print(f"    {idx}. {path}")
