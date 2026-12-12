"""CLI command registry and built-in command registration."""

from skylight.commands.album_commands import register_album_commands
from skylight.commands.media_commands import register_media_commands
from skylight.commands.playback_commands import register_playback_commands
from skylight.commands.playlist_commands import register_playlist_commands
from skylight.commands.registry import CommandContext, CommandRegistry, CommandSpec
from skylight.commands.system_commands import register_system_commands


def build_default_registry() -> CommandRegistry:
    """Create and populate the default Skylight ``CommandRegistry``."""
    registry = CommandRegistry()
    register_playback_commands(registry)
    register_playlist_commands(registry)
    register_album_commands(registry)
    register_media_commands(registry)
    register_system_commands(registry)
    return registry


__all__ = [
    "CommandContext",
    "CommandRegistry",
    "CommandSpec",
    "build_default_registry",
]

