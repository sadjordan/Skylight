"""Playlist management command handlers."""

from __future__ import annotations

from skylight.commands.registry import CommandContext, CommandRegistry
from skylight.services.search import search_song, song_from_index


def register_playlist_commands(registry: CommandRegistry) -> None:
    """Register playlist listing, editing, and switching commands."""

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
        category="Playlists",
        accepts_args=True,
    )
    def cmd_playlist_add(ctx: CommandContext, args: str) -> None:
        song_query = args
        while True:
            stripped = song_query.strip()
            if stripped.isdigit() and int(stripped) <= ctx.state.num_songs:
                index = (int(song_query) + ctx.state.count) % ctx.state.num_songs
                selected_song = ctx.state.song_dict[index][0]
                confirmation = input(
                    f"Add {selected_song} to playlist? (yes/no) \n"
                )
                if confirmation.lower() == "yes":
                    ctx.playlist_repo.add_song(
                        f"{ctx.config.default_directory}/{selected_song}"
                    )
                    break
                print("Operation Cancelled")
                break

            if song_query == "x":
                print("Operation Cancelled")
                break

            song_directory = search_song(
                song_query, ctx.state, threshold=ctx.config.fuzzy_threshold
            )
            if song_directory is None:
                song_query = input(
                    "Unable to find song, please enter the song you want to "
                    "add (enter x to quit): "
                )
            else:
                confirmation = input(
                    f"Add {song_directory} to playlist? (yes/no) \n"
                )
                if confirmation.lower() == "yes":
                    ctx.playlist_repo.add_song(
                        f"{ctx.config.default_directory}/{song_directory}"
                    )
                    break
                print("Operation Cancelled")
                break

    @registry.command(
        name="playlist remove",
        usage="playlist remove <song | queue_number>",
        description="Remove a song from the currently selected playlist.",
        category="Playlists",
        accepts_args=True,
    )
    def cmd_playlist_remove(ctx: CommandContext, args: str) -> None:
        song_query = args
        stripped = song_query.strip()
        if stripped.isdigit() and int(stripped) <= ctx.state.num_songs:
            if ctx.state.count != 0:
                song_directory = song_from_index(
                    int(song_query) + 1, ctx.state
                )
            else:
                song_directory = song_from_index(song_query, ctx.state)

            confirmation = input(
                f"Delete {song_directory} from playlist "
                f"{ctx.playlist_repo.selected_playlist}? (yes/no) \n"
            )
            if confirmation.lower() == "yes":
                ctx.playlist_repo.delete_song(
                    f"{ctx.config.default_directory}/{song_directory}"
                )
            else:
                print("Operation Cancelled")
        else:
            song_directory = search_song(
                song_query, ctx.state, threshold=ctx.config.fuzzy_threshold
            )
            if song_directory is None:
                print("Unable to find song; operation cancelled")
            else:
                confirmation = input(
                    f"Delete {song_directory} from playlist "
                    f"{ctx.playlist_repo.selected_playlist}? (yes/no) \n"
                )
                if confirmation.lower() == "yes":
                    ctx.playlist_repo.delete_song(
                        f"{ctx.config.default_directory}/{song_directory}"
                    )
                else:
                    print("Operation Cancelled")

    @registry.command(
        name="playlist switch",
        usage="playlist switch <name>",
        description="Switch active playback to another playlist.",
        category="Playlists",
        accepts_args=True,
    )
    def cmd_playlist_switch(ctx: CommandContext, args: str) -> None:
        match = ctx.playlist_repo.playlist_search(args)
        if match:
            if match != ctx.state.playlist:
                ctx.state.playlist = match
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
        print(f"Description for {ctx.playlist_repo.selected_playlist}:")
        print(ctx.playlist_repo.display_playlist_description())
        print("————————————————————————————————————————————————")

    @registry.command(
        name="playlist description -e",
        usage="playlist description -e",
        description="Add or edit the selected playlist description.",
        category="Playlists",
    )
    def cmd_playlist_description_edit(ctx: CommandContext, _args: str) -> None:
        ctx.playlist_repo.add_playlist_description()

    @registry.command(
        name="playlist delete",
        usage="playlist delete",
        description="Soft-delete the currently selected playlist.",
        category="Playlists",
    )
    def cmd_playlist_delete(ctx: CommandContext, _args: str) -> None:
        ctx.playlist_repo.delete_playlist()

