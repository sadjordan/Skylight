"""Tests for CommandRegistry matching, dispatch, and help generation."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock

from skylight.commands import CommandContext, CommandRegistry, build_default_registry
from skylight.config import AppConfig, PlayerState


def _make_dummy_context(registry: CommandRegistry) -> CommandContext:
    state = PlayerState()
    state.song_dict = {0: ("Song One.mp3", "music/Song One.mp3")}
    state.num_songs = 1
    return CommandContext(
        config=AppConfig(),
        state=state,
        db=MagicMock(),
        song_repo=MagicMock(),
        playlist_repo=MagicMock(),
        player=MagicMock(),
        downloader=MagicMock(),
        lyrics_service=MagicMock(),
        registry=registry,
    )


class CommandRegistryTests(unittest.IsolatedAsyncioTestCase):
    """Verify command resolution, argument extraction, and help output."""

    def setUp(self) -> None:
        self.registry = build_default_registry()
        self.ctx = _make_dummy_context(self.registry)

    async def test_space_and_k_alias_pause(self) -> None:
        self.assertTrue(await self.registry.dispatch(" ", self.ctx))
        self.assertTrue(await self.registry.dispatch("k", self.ctx))
        self.assertEqual(self.ctx.player.toggle_pause.call_count, 2)

    async def test_longest_prefix_matches_subcommands_first(self) -> None:
        spec_edit, args_edit = self.registry.resolve("playlist description -e")
        self.assertEqual(spec_edit.name, "playlist description -e")
        self.assertEqual(args_edit, "")

        spec_desc, args_desc = self.registry.resolve("playlist description")
        self.assertEqual(spec_desc.name, "playlist description")
        self.assertEqual(args_desc, "")

        spec_add, args_add = self.registry.resolve("playlist add Starlight")
        self.assertEqual(spec_add.name, "playlist add")
        self.assertEqual(args_add, "Starlight")

        spec_lyrics_search, args_ls = self.registry.resolve("lyrics search Muse")
        self.assertEqual(spec_lyrics_search.name, "lyrics search")
        self.assertEqual(args_ls, "Muse")

    async def test_unknown_command_prints_help_hint(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            matched = await self.registry.dispatch("notacommand", self.ctx)
        self.assertFalse(matched)
        self.assertIn("Type 'help'", buf.getvalue())

    async def test_help_lists_visible_commands_and_hides_debug(self) -> None:
        help_text = self.registry.format_help()
        self.assertIn("[Playback]", help_text)
        self.assertIn("[Playlists]", help_text)
        self.assertIn("play <song | queue_number>", help_text)
        self.assertIn("<space>", help_text)
        self.assertNotIn("Caddy and a Sunflower", help_text)
        self.assertNotIn("song_dict", help_text)

    async def test_help_topic_filters_playlist_group(self) -> None:
        topic_text = self.registry.format_help("playlist")
        self.assertIn("playlist create <name>", topic_text)
        self.assertIn("playlist switch <name>", topic_text)
        self.assertIn("playlist info [name]", topic_text)
        self.assertIn("examples:", topic_text)
        self.assertNotIn("download <url>", topic_text)

    async def test_new_qol_commands_registered(self) -> None:
        for cmd in (
            "lyrics reset",
            "lyrics status",
            "lyrics auto on",
            "lyrics retry",
            "duplicates",
            "info",
            "stats top",
            "playlist info",
            "queue mode smart",
            "queue scores",
        ):
            self.assertIsNotNone(self.registry.resolve(cmd), msg=cmd)

    async def test_help_aliases_h_and_question_mark(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertTrue(await self.registry.dispatch("h", self.ctx))
            self.assertTrue(await self.registry.dispatch("?", self.ctx))
        self.assertIn("Available commands", buf.getvalue())

    def test_duplicate_trigger_raises(self) -> None:
        reg = CommandRegistry()

        @reg.command(name="ping", aliases=("p",))
        def _ping(_ctx: CommandContext, _args: str) -> None:
            pass

        with self.assertRaises(ValueError):

            @reg.command(name="pong", aliases=("p",))
            def _pong(_ctx: CommandContext, _args: str) -> None:
                pass

