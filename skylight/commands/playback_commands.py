"""Playback and queue-inspection command handlers."""

from __future__ import annotations

from skylight.commands.registry import CommandContext, CommandRegistry
from skylight.db.database import utc_days_ago_str
from skylight.services.smart_queue import compute_percentile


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
        description="Shuffle the queue (or regenerate a fresh smart queue).",
        category="Queue & Info",
    )
    def cmd_shuffle(ctx: CommandContext, _args: str) -> None:
        ctx.player.shuffle_queue()

    @registry.command(
        name="queue mode",
        usage="queue mode [smart | static]",
        description="View or toggle smart dynamic queuing for the active playlist.",
        examples=("queue mode", "queue mode smart", "queue mode static"),
        category="Queue & Info",
        accepts_args=True,
    )
    def cmd_queue_mode(ctx: CommandContext, args: str) -> None:
        arg = args.strip().lower()
        if not arg:
            mode = "smart" if ctx.state.smart_queue_active else "static"
            print(
                f"Active playlist '{ctx.state.playlist}' is in {mode} queue mode."
            )
            return
        if arg not in ("smart", "static"):
            print("Usage: queue mode [smart | static]")
            return
        enabled = arg == "smart"
        ctx.playlist_repo.set_smart_queue_enabled(ctx.state.playlist, enabled)
        print(
            f"Switched '{ctx.state.playlist}' to {arg} queue mode. Reloading..."
        )
        ctx.player.request_reload()
        ctx.should_break_input_loop = True

    @registry.command(
        name="queue scores",
        usage="queue scores [limit]",
        description="Show 30-day smart-queue points and active cooldowns.",
        examples=("queue scores", "queue scores 15"),
        category="Queue & Info",
        accepts_args=True,
    )
    def cmd_queue_scores(ctx: CommandContext, args: str) -> None:
        limit = int(args) if args.strip().isdigit() else 15
        if ctx.state.playlist_songs:
            paths = [
                ctx.state.playlist_songs[i][1]
                for i in range(ctx.state.playlist_num_songs)
            ]
        else:
            paths = [
                ctx.state.song_dict[i][1] for i in range(ctx.state.num_songs)
            ]
        songs = ctx.song_repo.get_songs_by_paths(paths)
        if not songs:
            print("No songs in active playlist.")
            return

        cfg = ctx.player.smart_queue_config
        engine = ctx.player.smart_queue_engine
        since_utc = utc_days_ago_str(cfg.window_days)
        events = (
            ctx.log_repo.get_events_since(since_utc)
            if ctx.log_repo is not None
            else []
        )
        current_seq = ctx.song_repo.get_global_play_seq()
        pts_map = engine.compute_song_points(songs, events)
        median = compute_percentile(
            list(pts_map.values()), cfg.random_selection.percentile
        )

        ordered = sorted(
            songs,
            key=lambda s: (-pts_map[s.file_directory], s.file_directory),
        )
        print(
            f"\n— Smart Queue Scores ({cfg.window_days}d window, "
            f"median={median:.1f}, seq={current_seq}) —"
        )
        for idx, rec in enumerate(ordered[:limit], start=1):
            pts = pts_map[rec.file_directory]
            pt_cd = max(0, rec.point_cooldown_until - current_seq)
            rnd_cd = max(0, rec.random_cooldown_until - current_seq)
            cd_parts = []
            if pt_cd > 0:
                cd_parts.append(f"pt_cd={pt_cd}")
            if rnd_cd > 0:
                cd_parts.append(f"rnd_cd={rnd_cd}")
            cd_str = f" [{', '.join(cd_parts)}]" if cd_parts else ""
            print(f"  {idx:>2}. {pts:>5.1f} pts | {rec.file_directory}{cd_str}")

