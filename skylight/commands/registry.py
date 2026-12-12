"""Command registry, dispatch engine, and automatic help formatting."""

from __future__ import annotations

import inspect
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Awaitable, Callable

if TYPE_CHECKING:
    from skylight.audio.player import MusicPlayer
    from skylight.config import AppConfig, PlayerState
    from skylight.db.database import Database
    from skylight.db.log_repository import LogRepository
    from skylight.db.playlist_repository import PlaylistRepository
    from skylight.db.song_repository import SongRepository
    from skylight.services.downloader import YouTubeDownloader
    from skylight.services.lyrics import LyricsService


@dataclass
class CommandContext:
    """Runtime dependencies and session flags passed to command handlers."""

    config: AppConfig
    state: PlayerState
    db: Database
    song_repo: SongRepository
    playlist_repo: PlaylistRepository
    player: MusicPlayer
    downloader: YouTubeDownloader
    lyrics_service: LyricsService
    registry: CommandRegistry
    log_repo: LogRepository | None = None
    lyrics_worker: object | None = None
    duplicate_detector: object | None = None
    album_service: object | None = None
    should_break_input_loop: bool = False
    should_quit: bool = False


CommandHandler = Callable[[CommandContext, str], Awaitable[None] | None]


@dataclass(frozen=True)
class CommandSpec:
    """Metadata and handler for a single registered CLI command."""

    name: str
    handler: CommandHandler
    aliases: tuple[str, ...] = ()
    usage: str = ""
    description: str = ""
    examples: tuple[str, ...] = ()
    category: str = "General"
    accepts_args: bool = False
    hidden: bool = False


class CommandRegistry:
    """Stores CLI command definitions, resolves input, and builds help output."""

    def __init__(self) -> None:
        self._commands: list[CommandSpec] = []
        self._triggers: dict[str, CommandSpec] = {}
        self._sorted_triggers: list[tuple[str, CommandSpec]] = []

    @property
    def commands(self) -> tuple[CommandSpec, ...]:
        """Return all registered commands in registration order."""
        return tuple(self._commands)

    def register(self, spec: CommandSpec) -> CommandSpec:
        """Register a ``CommandSpec`` and index its primary name and aliases."""
        all_triggers = (spec.name, *spec.aliases)
        for trigger in all_triggers:
            if trigger in self._triggers:
                existing = self._triggers[trigger]
                raise ValueError(
                    f"Command trigger {trigger!r} is already registered to "
                    f"{existing.name!r}"
                )

        self._commands.append(spec)
        for trigger in all_triggers:
            self._triggers[trigger] = spec

        # Longest trigger first so multi-word subcommands (e.g. "playlist add")
        # match before their parent prefix (e.g. "playlist").
        self._sorted_triggers = sorted(
            self._triggers.items(),
            key=lambda item: (len(item[0]), item[0] == item[1].name),
            reverse=True,
        )
        return spec

    def command(
        self,
        name: str,
        *,
        aliases: tuple[str, ...] = (),
        usage: str = "",
        description: str = "",
        examples: tuple[str, ...] = (),
        category: str = "General",
        accepts_args: bool = False,
        hidden: bool = False,
    ) -> Callable[[CommandHandler], CommandHandler]:
        """Decorator for registering a function as a CLI command handler."""

        def decorator(func: CommandHandler) -> CommandHandler:
            spec = CommandSpec(
                name=name,
                handler=func,
                aliases=aliases,
                usage=usage or name,
                description=description,
                examples=examples,
                category=category,
                accepts_args=accepts_args,
                hidden=hidden,
            )
            self.register(spec)
            return func

        return decorator

    def resolve(self, raw_input: str) -> tuple[CommandSpec, str] | None:
        """Match ``raw_input`` against registered triggers and extract arguments."""
        if raw_input == " " and " " in self._triggers:
            return self._triggers[" "], ""

        cmd = raw_input.strip()
        if not cmd:
            return None

        for trigger, spec in self._sorted_triggers:
            if trigger == " ":
                continue
            if not spec.accepts_args:
                if cmd == trigger:
                    return spec, ""
            else:
                if cmd == trigger:
                    return spec, ""
                if cmd.startswith(trigger + " "):
                    return spec, cmd[len(trigger) + 1 :].strip()

        return None

    async def dispatch(self, raw_input: str, ctx: CommandContext) -> bool:
        """Resolve and execute the handler for ``raw_input``.

        Returns ``True`` if a command matched and ran, ``False`` otherwise.
        """
        if raw_input != " " and not raw_input.strip():
            return False

        if ctx.log_repo is not None:
            action = " " if raw_input == " " else raw_input.strip()
            ctx.log_repo.log_action(action)

        resolved = self.resolve(raw_input)
        if resolved is None:
            print("Unknown command. Type 'help' to see available commands.")
            return False

        spec, args = resolved
        result = spec.handler(ctx, args)
        if inspect.isawaitable(result):
            await result
        return True

    @staticmethod
    def _format_alias(alias: str) -> str:
        return "<space>" if alias == " " else alias

    def format_help(self, topic: str = "") -> str:
        """Build a formatted CLI help listing, optionally filtered by ``topic``."""
        visible = [spec for spec in self._commands if not spec.hidden]
        topic_clean = topic.strip().lower()

        if topic_clean:
            matches = [
                spec
                for spec in visible
                if spec.name.lower() == topic_clean
                or any(a.lower() == topic_clean for a in spec.aliases)
                or spec.name.lower().startswith(topic_clean + " ")
            ]
            if not matches:
                return f"No help entry found for '{topic.strip()}'."
            lines = [f"Help for '{topic.strip()}':"]
            for spec in matches:
                alias_str = (
                    " (aliases: "
                    + ", ".join(self._format_alias(a) for a in spec.aliases)
                    + ")"
                    if spec.aliases
                    else ""
                )
                lines.append(
                    f"  {spec.usage:<32} {spec.description}{alias_str}"
                )
                if spec.examples:
                    lines.append(
                        f"    examples: {', '.join(spec.examples)}"
                    )
            return "\n".join(lines)

        grouped: dict[str, list[CommandSpec]] = defaultdict(list)
        for spec in visible:
            grouped[spec.category].append(spec)

        lines = ["Available commands (type 'help <command>' for details):"]
        for category, specs in grouped.items():
            lines.append(f"\n[{category}]")
            for spec in specs:
                alias_str = (
                    " ["
                    + ", ".join(self._format_alias(a) for a in spec.aliases)
                    + "]"
                    if spec.aliases
                    else ""
                )
                left = f"{spec.usage}{alias_str}"
                lines.append(f"  {left:<38} {spec.description}")
        return "\n".join(lines)

