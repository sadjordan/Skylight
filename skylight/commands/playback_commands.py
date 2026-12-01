"""Playback and queue-inspection command handlers."""

from __future__ import annotations

from skylight.commands.registry import CommandContext, CommandRegistry


def register_playback_commands(registry: CommandRegistry) -> None:
    """Register audio playback and queue-inspection commands."""

    @registry.command(
        name="pause",
        aliases=(" ", "k"),
        usage="pause",
        description="Pause or unpause the current song.",
        category="Playback",
    )
    def cmd_pause(ctx: CommandContext, _args: str) -> None:
        ctx.player.toggle_pause()

    @registry.command(
        name="next",
        aliases=("l",),
        usage="next",
        description="Skip to the next song.",
        category="Playback",
    )
    def cmd_next(ctx: CommandContext, _args: str) -> None:
        ctx.player.skip_next()

    @registry.command(
        name="prev",
        aliases=("j",),
        usage="prev",
        description="Go back to the previous song.",
        category="Playback",
    )
    def cmd_prev(ctx: CommandContext, _args: str) -> None:
        ctx.player.skip_previous()

    @registry.command(
        name="random",
        aliases=("R",),
        usage="random",
        description="Skip forward by a random number of songs.",
        category="Playback",
    )
    def cmd_random(ctx: CommandContext, _args: str) -> None:
        ctx.player.random_skip()

    @registry.command(
        name="repeat",
        aliases=("r",),
        usage="repeat",
        description="Toggle repeat for the current song.",
        category="Playback",
    )
    def cmd_repeat(ctx: CommandContext, _args: str) -> None:
        ctx.player.toggle_repeat()

    @registry.command(
        name="play",
        usage="play <song | queue_number>",
        description="Jump to a specific song by queue number or fuzzy title.",
        examples=("play 3", "play Starlight"),
        category="Playback",
        accepts_args=True,
    )
    def cmd_play(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: play <song | queue_number>")
            return
        ctx.player.play_by_query(args)

    @registry.command(
        name="upnext",
        aliases=(">",),
        usage="upnext",
        description="Display the next song in the queue.",
        category="Queue & Info",
    )
    def cmd_upnext(ctx: CommandContext, _args: str) -> None:
        ctx.player.print_next_song()

    @registry.command(
        name="previous",
        aliases=("<",),
        usage="previous",
        description="Display the previously played song.",
        category="Queue & Info",
    )
    def cmd_previous(ctx: CommandContext, _args: str) -> None:
        ctx.player.print_previous_song()

    @registry.command(
        name="now",
        aliases=("n",),
        usage="now",
        description="Display the currently playing song.",
        category="Queue & Info",
    )
    def cmd_now(ctx: CommandContext, _args: str) -> None:
        ctx.player.print_now_playing()

    @registry.command(
        name="queue",
        aliases=("q",),
        usage="queue",
        description="Display the current song and upcoming queue.",
        category="Queue & Info",
    )
    def cmd_queue(ctx: CommandContext, _args: str) -> None:
        ctx.player.print_queue()

    @registry.command(
        name="shuffle",
        aliases=("s",),
        usage="shuffle",
        description="Shuffle the current playback queue.",
        category="Queue & Info",
    )
    def cmd_shuffle(ctx: CommandContext, _args: str) -> None:
        ctx.player.shuffle_queue()

