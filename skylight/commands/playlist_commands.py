"""Playlist management and metadata inspection command handlers."""

from __future__ import annotations

from skylight.cli_helpers import prompt_yes_no
from skylight.commands.registry import CommandContext, CommandRegistry
from skylight.services.search import search_song, song_from_index


def register_playlist_commands(registry: CommandRegistry) -> None:
    """Register playlist listing, editing, inspection, and switching commands."""

    @registry.command(
        name="playlist",
        usage="playlist",
        description="List all active playlists.",
        category="Playlists",
    )
    def cmd_playlist_list(ctx: CommandContext, _args: str) -> None:
        playlists = ctx.playlist_repo.playlist_list()
        print()
        for playlist in playlists:
            print(playlist)

    @registry.command(
        name="playlist create",
        usage="playlist create <name>",
        description="Create a new playlist.",
        examples=("playlist create Chill",),
        category="Playlists",
        accepts_args=True,
    )
    def cmd_playlist_create(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: playlist create <name>")
            return
        ctx.playlist_repo.create_playlists(args)

    @registry.command(
        name="playlist select",
        usage="playlist select <name>",
        description="Select a playlist for editing.",
        examples=("playlist select Chill",),
        category="Playlists",
        accepts_args=True,
    )
    def cmd_playlist_select(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: playlist select <name>")
            return
        ctx.playlist_repo.select_playlist(args)

    @registry.command(
        name="playlist add",
        usage="playlist add <song | queue_number>",
        description="Add a song to the currently selected playlist.",
        examples=("playlist add 3", "playlist add Starlight"),
        category="Playlists",
        accepts_args=True,
    )
    def cmd_playlist_add(ctx: CommandContext, args: str) -> None:
        if ctx.playlist_repo.selection_check():
            print("No playlist selected!")
            return

        song_query = args
        while True:
            stripped = song_query.strip()
            if (
                stripped.isdigit()
                and ctx.state.num_songs > 0
                and int(stripped) <= ctx.state.num_songs
            ):
                index = (int(song_query) + ctx.state.count) % ctx.state.num_songs
                selected_song = ctx.state.song_dict[index][0]
                if prompt_yes_no(f"Add {selected_song} to playlist? (yes/no)\n"):
                    ctx.playlist_repo.add_song(
                        f"{ctx.config.default_directory}/{selected_song}"
                    )
                else:
                    print("Operation Cancelled")
                break

            if song_query == "x":
                print("Operation Cancelled")
                break

            song_directory = search_song(
                song_query,
                ctx.state,
                threshold=ctx.config.fuzzy_threshold,
                metadata_map=ctx.player.queue_metadata_map(),
            )
            if song_directory is None:
                song_query = input(
                    "Unable to find song, please enter the song you want to "
                    "add (enter x to quit): "
                )
            else:
                if prompt_yes_no(f"Add {song_directory} to playlist? (yes/no)\n"):
                    ctx.playlist_repo.add_song(
                        f"{ctx.config.default_directory}/{song_directory}"
                    )
                else:
                    print("Operation Cancelled")
                break

    @registry.command(
        name="playlist remove",
        usage="playlist remove <song | queue_number>",
        description="Remove a song from the currently selected playlist.",
        examples=("playlist remove 2", "playlist remove Starlight"),
        category="Playlists",
        accepts_args=True,
    )
    def cmd_playlist_remove(ctx: CommandContext, args: str) -> None:
        if ctx.playlist_repo.selection_check():
            print("No playlist selected!")
            return

        song_query = args
        stripped = song_query.strip()
        if (
            stripped.isdigit()
            and ctx.state.num_songs > 0
            and int(stripped) <= ctx.state.num_songs
        ):
            if ctx.state.count != 0:
                song_directory = song_from_index(int(song_query) + 1, ctx.state)
            else:
                song_directory = song_from_index(song_query, ctx.state)

            if prompt_yes_no(
                f"Delete {song_directory} from playlist "
                f"{ctx.playlist_repo.selected_playlist}? (yes/no)\n"
            ):
                ctx.playlist_repo.delete_song(
                    f"{ctx.config.default_directory}/{song_directory}"
                )
            else:
                print("Operation Cancelled")
        else:
            song_directory = search_song(
                song_query,
                ctx.state,
                threshold=ctx.config.fuzzy_threshold,
                metadata_map=ctx.player.queue_metadata_map(),
            )
            if song_directory is None:
                print("Unable to find song; operation cancelled")
            elif prompt_yes_no(
                f"Delete {song_directory} from playlist "
                f"{ctx.playlist_repo.selected_playlist}? (yes/no)\n"
            ):
                ctx.playlist_repo.delete_song(
                    f"{ctx.config.default_directory}/{song_directory}"
                )
            else:
                print("Operation Cancelled")

    @registry.command(
        name="playlist switch",
        usage="playlist switch <name>",
        description="Switch active playback to another playlist.",
        examples=("playlist switch Chill",),
        category="Playlists",
        accepts_args=True,
    )
    def cmd_playlist_switch(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: playlist switch <name>")
            return
        match = ctx.playlist_repo.playlist_search(args)
        if match:
            if (
                match != ctx.state.playlist
                or ctx.state.playlist_type != "playlist"
            ):
                ctx.player.record_playlist_switch_skip()
                ctx.state.playlist = match
                ctx.state.playlist_type = "playlist"
                ctx.player.request_reload()
                ctx.should_break_input_loop = True
            else:
                print("You are already listening to the playlist!")
        else:
            print("Unable to find playlist")

    @registry.command(
        name="playlist description",
        usage="playlist description",
        description="Display the description of the selected playlist.",
        category="Playlists",
    )
    def cmd_playlist_description(ctx: CommandContext, _args: str) -> None:
        if ctx.playlist_repo.selection_check():
            print("No playlist selected!")
            return
        description = ctx.playlist_repo.display_playlist_description()
        print(f"Description for {ctx.playlist_repo.selected_playlist}:")
        print(description if description else "No description set.")
        print("————————————————————————————————————————————————")

    @registry.command(
        name="playlist description -e",
        usage="playlist description -e",
        description="Add, replace, append, or edit the selected playlist description.",
        category="Playlists",
    )
    def cmd_playlist_description_edit(ctx: CommandContext, _args: str) -> None:
        ctx.playlist_repo.add_playlist_description()

    @registry.command(
        name="playlist info",
        usage="playlist info [name]",
        description="Show metadata and stats for a playlist (defaults to active).",
        examples=("playlist info", "playlist info default"),
        category="Playlists",
        accepts_args=True,
    )
    def cmd_playlist_info(ctx: CommandContext, args: str) -> None:
        if args.strip():
            matched = ctx.playlist_repo.playlist_search(args.strip())
            if not matched:
                print("Unable to find playlist")
                return
            target = matched
        elif not ctx.playlist_repo.selection_check():
            target = ctx.playlist_repo.selected_playlist
        else:
            target = ctx.state.playlist

        info = ctx.playlist_repo.get_playlist_info(target)
        if info is None:
            print(f"Playlist '{target}' not found.")
            return

        print(f"\n— Playlist Info: {info.playlist_name} —")
        print(f"  Songs:          {info.song_count}")
        print(f"  Smart Queue:    {'Enabled' if info.smart_queue_enabled else 'Disabled'}")
        print(f"  Created (UTC):  {info.created_on}")
        print(f"  Last Accessed:  {info.last_accessed or 'Never'}")
        print(f"  Switched To:    {info.switched_to}")
        print(f"  Songs Listened: {info.songs_listened}")
        print(f"  Description:    {info.description or 'None'}")

    @registry.command(
        name="playlist delete",
        usage="playlist delete",
        description="Soft-delete the currently selected playlist.",
        category="Playlists",
    )
    def cmd_playlist_delete(ctx: CommandContext, _args: str) -> None:
        ctx.playlist_repo.delete_playlist()
