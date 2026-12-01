"""System, help, lifecycle, and legacy debug command handlers."""

from __future__ import annotations

import os

from skylight.commands.registry import CommandContext, CommandRegistry


def register_system_commands(registry: CommandRegistry) -> None:
    """Register help, reload, quit, and hidden diagnostic commands."""

    @registry.command(
        name="help",
        aliases=("h", "?"),
        usage="help [command]",
        description="List all commands or show details for a specific command.",
        category="System",
        accepts_args=True,
    )
    def cmd_help(ctx: CommandContext, args: str) -> None:
        print(ctx.registry.format_help(args))

    @registry.command(
        name="reload",
        usage="reload",
        description="Reload the player and active playlist.",
        category="System",
    )
    def cmd_reload(ctx: CommandContext, _args: str) -> None:
        ctx.player.request_reload()
        ctx.should_break_input_loop = True

    @registry.command(
        name="quit",
        aliases=("Q",),
        usage="quit",
        description="Stop playback and exit Skylight.",
        category="System",
    )
    def cmd_quit(ctx: CommandContext, _args: str) -> None:
        ctx.player.stop_music()
        print("Quitting player.")
        ctx.should_quit = True
        ctx.should_break_input_loop = True
        os._exit(0)

    # Hidden legacy/easter-egg/debug commands preserved 1:1 from The_Skylight.py
    @registry.command(
        name="Caddy and a Sunflower",
        description="Easter egg quote.",
        category="Hidden",
        hidden=True,
    )
    def cmd_easter_egg(_ctx: CommandContext, _args: str) -> None:
        print(
            "The blind eyes turned, the excuses made, the insidious lies "
            "whispered into the ear of a child"
        )

    @registry.command(
        name="test",
        description="Legacy test command.",
        category="Debug",
        hidden=True,
    )
    def cmd_test(ctx: CommandContext, _args: str) -> None:
        ctx.playlist_repo.delete_song(
            "music/Muse - Starlight [Official Music Video].mp3"
        )

    @registry.command(
        name="test2",
        description="Legacy schema migration test command.",
        category="Debug",
        hidden=True,
    )
    def cmd_test2(ctx: CommandContext, _args: str) -> None:
        ctx.db.ensure_playlist_deleted_column()

    @registry.command(
        name="num_songs",
        description="Print number of loaded songs.",
        category="Debug",
        hidden=True,
    )
    def cmd_num_songs(ctx: CommandContext, _args: str) -> None:
        print(ctx.state.num_songs)

    @registry.command(
        name="count",
        description="Print current queue index.",
        category="Debug",
        hidden=True,
    )
    def cmd_count(ctx: CommandContext, _args: str) -> None:
        print(ctx.state.count)

    @registry.command(
        name="song_dict",
        description="Print internal song dictionary.",
        category="Debug",
        hidden=True,
    )
    def cmd_song_dict(ctx: CommandContext, _args: str) -> None:
        print(ctx.state.song_dict)

