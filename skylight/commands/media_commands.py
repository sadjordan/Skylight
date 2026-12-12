"""Download, lyrics, metadata stats, duplicate, and QR command handlers."""

from __future__ import annotations

from skylight.cli_helpers import prompt_yes_no
from skylight.commands.registry import CommandContext, CommandRegistry
from skylight.services.qrcode_service import create_qr_code
from skylight.services.search import search_song, song_from_index


def register_media_commands(registry: CommandRegistry) -> None:
    """Register download, lyrics, metadata stats, duplicate, and QR commands."""

    @registry.command(
        name="query",
        usage="query <search_term>",
        description="Search YouTube and optionally download a track.",
        examples=("query Muse Starlight",),
        category="Downloads & Lyrics",
        accepts_args=True,
    )
    def cmd_query(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: query <search_term>")
            return

        try:
            results = ctx.downloader.search_videos(args, limit=10)
        except Exception as exc:
            print(f"Error querying YouTube: {exc}")
            return

        items = results.get("result") or []
        if not items:
            print("No YouTube results found.")
            return

        top_video = items[0]
        print("Top result: ")
        print(top_video["title"])
        print(top_video["link"])

        selected_video = [top_video["title"], top_video["link"]]
        response = input(
            "Would you like to download this? "
            "(For more results use query more) \n"
        )

        while response.startswith("query ") or response.isdigit():
            if response == "query more":
                for count, video in enumerate(items, start=1):
                    print(f"{count}.\t{video['title']}")
                    print(video["link"] + "\n")
                print("To select a video for download, use [list position]")
            elif response.startswith("query "):
                print("Unknown command, please enter a valid command")
            elif response.isdigit():
                index = int(response) - 1
                if 0 <= index < len(items):
                    temp = items[index]
                    selected_video = [temp["title"], temp["link"]]
                else:
                    print(f"Please select a number between 1 and {len(items)}.")

            response = input(
                "Would you like to download the selected video "
                f"({selected_video[0]})? \n"
            )

        if response.strip().lower() in ("yes", "y"):
            try:
                ctx.downloader.download_audio_and_register(
                    selected_video[1], selected_video[0]
                )
            except Exception as exc:
                print(f"Error downloading: {exc}")
        else:
            print("Operation cancelled")

    @registry.command(
        name="download",
        usage="download <url>",
        description="Download an MP3 directly from a YouTube URL.",
        examples=("download https://www.youtube.com/watch?v=...",),
        category="Downloads & Lyrics",
        accepts_args=True,
    )
    def cmd_download(ctx: CommandContext, args: str) -> None:
        if not args:
            print("Usage: download <url>")
            return
        try:
            ctx.downloader.download_song_from_link(args)
        except Exception as exc:
            print(f"Error downloading: {exc}")

    @registry.command(
        name="youtube auth",
        usage="youtube auth <browser|off>",
        description=(
            "Use or disable cookies from a browser where you are signed in; "
            "the setting lasts for this app session."
        ),
        examples=("youtube auth chrome", "youtube auth off"),
        category="Downloads & Lyrics",
        accepts_args=True,
    )
    def cmd_youtube_auth(ctx: CommandContext, args: str) -> None:
        browser = args.strip().lower()
        if not browser:
            current = ctx.downloader.cookies_from_browser or "disabled"
            print(f"YouTube browser cookies: {current}")
            print(
                "Usage: youtube auth <browser|off>. Supported browsers: "
                + ", ".join(ctx.downloader.COOKIE_BROWSER_SOURCES)
            )
            return
        if browser == "off":
            ctx.downloader.set_browser_cookies(None)
            print("YouTube browser cookies disabled for this app session.")
            return
        try:
            ctx.downloader.set_browser_cookies(browser)
        except ValueError:
            print(
                f"Unsupported browser '{browser}'. Supported browsers: "
                + ", ".join(ctx.downloader.COOKIE_BROWSER_SOURCES)
            )
            return
        print(
            f"Enabled {browser} cookies for this app session. Ensure you are "
            "already signed in to YouTube in that browser."
        )

    @registry.command(
        name="lyrics",
        usage="lyrics",
        description="Display stored lyrics for the current song.",
        category="Downloads & Lyrics",
    )
    def cmd_lyrics(ctx: CommandContext, _args: str) -> None:
        if ctx.state.num_songs == 0:
            print("Queue is empty.")
            return
        song_filename = ctx.state.current_song()[0]
        ctx.lyrics_service.display_lyrics(song_filename)

    @registry.command(
        name="lyrics -c",
        usage="lyrics -c",
        description="Fetch and save lyrics for the currently playing song.",
        category="Downloads & Lyrics",
    )
    def cmd_lyrics_current(ctx: CommandContext, _args: str) -> None:
        if ctx.state.num_songs == 0:
            print("Queue is empty.")
            return
        song_filename = ctx.state.current_song()[0]
        ctx.lyrics_service.song_name_artist_extraction(song_filename)

    @registry.command(
        name="lyrics search",
        usage="lyrics search <song_query>",
        description="Search for a song and fetch its lyrics.",
        examples=("lyrics search Starlight",),
        category="Downloads & Lyrics",
        accepts_args=True,
    )
    def cmd_lyrics_search(ctx: CommandContext, args: str) -> None:
        lyrics_query = args
        while True:
            if lyrics_query == "x":
                print("Operation Cancelled")
                break
            song_directory = search_song(
                lyrics_query,
                ctx.state,
                threshold=ctx.config.fuzzy_threshold,
                metadata_map=ctx.player.queue_metadata_map(),
            )
            if song_directory is None:
                lyrics_query = input(
                    "Unable to find song, please enter the song you want "
                    "lyrics for (enter x to quit): "
                )
            else:
                print(song_directory)
                if prompt_yes_no(
                    f"Find lyrics for {song_directory}? (yes/no) \n"
                ):
                    ctx.lyrics_service.song_name_artist_extraction(
                        song_directory
                    )
                else:
                    print("Operation Cancelled")
                break

    @registry.command(
        name="lyrics status",
        usage="lyrics status",
        description="Show cached, pending, and failed lyrics counts.",
        category="Downloads & Lyrics",
    )
    def cmd_lyrics_status(ctx: CommandContext, _args: str) -> None:
        counts = ctx.song_repo.get_lyrics_status_counts()
        worker_state = (
            "running"
            if ctx.lyrics_worker is not None and ctx.lyrics_worker.enabled
            else "paused"
        )
        print("\n— Lyrics Extraction Status —")
        print(f"  Background Worker: {worker_state}")
        print(f"  Total Songs:       {counts['total']}")
        print(f"  Cached Lyrics:     {counts['cached']}")
        print(f"  Pending:           {counts['pending']}")
        print(f"  Failed (error=1):  {counts['failed']}")

    @registry.command(
        name="lyrics auto",
        usage="lyrics auto [on | off]",
        description="Pause, resume, or inspect background lyrics extraction.",
        examples=("lyrics auto off", "lyrics auto on"),
        category="Downloads & Lyrics",
        accepts_args=True,
    )
    def cmd_lyrics_auto(ctx: CommandContext, args: str) -> None:
        if ctx.lyrics_worker is None:
            print("Background lyrics worker is not active.")
            return
        arg = args.strip().lower()
        if arg == "on":
            ctx.lyrics_worker.resume()
            print("Background lyrics extraction resumed.")
        elif arg == "off":
            ctx.lyrics_worker.pause()
            print("Background lyrics extraction paused.")
        elif not arg:
            state_label = "on" if ctx.lyrics_worker.enabled else "off"
            print(f"Background lyrics extraction is currently {state_label}.")
        else:
            print("Usage: lyrics auto [on | off]")

    @registry.command(
        name="lyrics retry",
        usage="lyrics retry",
        description="Clear failed lyrics flags so background extraction retries them.",
        category="Downloads & Lyrics",
    )
    def cmd_lyrics_retry(ctx: CommandContext, _args: str) -> None:
        count = ctx.song_repo.reset_failed_lyrics_flags()
        print(f"Queued {count} previously failed song(s) for lyrics retry.")

    @registry.command(
        name="lyrics reset",
        usage="lyrics reset",
        description="Interactively re-match artist/title and lyrics for the current song.",
        category="Downloads & Lyrics",
    )
    def cmd_lyrics_reset(ctx: CommandContext, _args: str) -> None:
        if ctx.state.num_songs == 0:
            print("Queue is empty.")
            return

        song_filename, file_directory = ctx.state.current_song()
        print(f"\nResetting lyrics for: {song_filename}")
        candidates = ctx.lyrics_service.get_reset_candidates(
            song_filename, limit=3
        )

        if candidates:
            print("Suggested artist & song options:")
            for idx, (artist, title) in enumerate(candidates, start=1):
                print(f"  {idx}. {artist} - {title}")
        else:
            print("No automatic artist/song candidates found.")

        choice = input(
            "Choose an option (1-3), 'm' to enter manually, or 'x' to cancel: "
        ).strip()

        chosen_artist: str
        chosen_title: str
        if choice.lower() == "x":
            print("Operation Cancelled")
            return
        if choice.lower() == "m":
            chosen_artist = input("Enter artist name: ").strip()
            chosen_title = input("Enter song name: ").strip()
            if not chosen_artist or not chosen_title:
                print("Artist and song name are required. Operation Cancelled.")
                return
        elif choice.isdigit() and 1 <= int(choice) <= len(candidates):
            chosen_artist, chosen_title = candidates[int(choice) - 1]
        else:
            print("Invalid selection. Operation Cancelled.")
            return

        lyrics, provider = ctx.lyrics_service.fetch_lyrics_with_fallback(
            chosen_artist, chosen_title
        )
        if not lyrics:
            print(
                f"No lyrics found for '{chosen_artist} - {chosen_title}'. "
                "Existing record unchanged."
            )
            return

        print(f"\n— Retrieved Lyrics ({provider}) —")
        print(lyrics)
        print("————————————————————————————————")
        if prompt_yes_no(
            "Confirm these lyrics are correct and save to library? (yes/no)\n"
        ):
            ctx.lyrics_service.song_repo.update_lyrics(
                file_directory,
                lyrics,
                artist_name=chosen_artist,
                song_name=chosen_title,
            )
            print("Lyrics updated!")
        else:
            print("Operation Cancelled")

    @registry.command(
        name="duplicates",
        usage="duplicates",
        description="Scan the music library for exact binary and near-title duplicates.",
        category="Library & Stats",
    )
    def cmd_duplicates(ctx: CommandContext, _args: str) -> None:
        if ctx.duplicate_detector is None:
            print("Duplicate detector unavailable.")
            return
        report = ctx.duplicate_detector.scan_library(
            ctx.config.default_directory
        )
        print("\n— Duplicate Scan Report —")
        if not report.exact_groups and not report.near_title_pairs:
            print("  No duplicates detected.")
            return

        if report.exact_groups:
            print("  Exact file duplicates (identical SHA-256):")
            for group in report.exact_groups:
                print("    - " + " == ".join(group))

        if report.near_title_pairs:
            print("  Near-duplicate titles:")
            for file_a, file_b, score in report.near_title_pairs:
                print(f"    - ({score:.0f}%) {file_a}  <->  {file_b}")

    @registry.command(
        name="info",
        usage="info [song | queue_number]",
        description="Show metadata and play/skip stats for a song (defaults to current).",
        examples=("info", "info 2", "info Starlight"),
        category="Library & Stats",
        accepts_args=True,
    )
    def cmd_info(ctx: CommandContext, args: str) -> None:
        if ctx.state.num_songs == 0:
            print("Queue is empty.")
            return

        query = args.strip()
        target_path: str | None = None
        if not query:
            target_path = ctx.state.current_song()[1]
        elif query.isdigit() and int(query) <= ctx.state.num_songs:
            matched_name = song_from_index(query, ctx.state, output="name")
            if isinstance(matched_name, str):
                target_path = f"{ctx.config.default_directory}/{matched_name}"
        else:
            matched_name = search_song(
                query,
                ctx.state,
                threshold=ctx.config.fuzzy_threshold,
                metadata_map=ctx.player.queue_metadata_map(),
            )
            if matched_name:
                target_path = f"{ctx.config.default_directory}/{matched_name}"

        if not target_path:
            print("Unable to find song.")
            return

        rec = ctx.song_repo.get_song_record(target_path)
        if rec is None:
            print(f"No database record found for {target_path}.")
            return

        total_events = rec.times_listened + rec.times_skipped
        skip_rate = (
            f"{(rec.times_skipped / total_events) * 100:.1f}%"
            if total_events > 0
            else "N/A"
        )
        print(f"\n— Song Info: {rec.file_directory} —")
        print(f"  Artist:         {rec.artist_name or 'Unknown'}")
        print(f"  Title:          {rec.song_name or 'Unknown'}")
        print(f"  Listened:       {rec.times_listened}")
        print(f"  Skipped:        {rec.times_skipped} (skip rate: {skip_rate})")
        print(
            "  Skip Breakdown: "
            f"next={rec.skips_next}, shuffle={rec.skips_shuffle}, "
            f"play={rec.skips_play_other}, switch={rec.skips_playlist_switch}"
        )
        print(f"  Skip Streak:    {rec.consecutive_skips}")
        print(f"  Last Listened:  {rec.last_listened_to or 'Never'}")
        print(f"  Source URL:     {rec.downloaded_from or 'None'}")
        print(f"  Has Lyrics:     {'Yes' if rec.lyrics else 'No'}")

    @registry.command(
        name="stats top",
        usage="stats top",
        description="Show top played, most skipped, and recently played songs.",
        category="Library & Stats",
    )
    def cmd_stats_top(ctx: CommandContext, _args: str) -> None:
        most_listened = ctx.song_repo.get_top_songs("times_listened", limit=5)
        most_skipped = ctx.song_repo.get_top_songs("times_skipped", limit=5)
        recent = ctx.song_repo.get_top_songs("last_listened_to", limit=5)

        print("\n— Top Listened —")
        for idx, rec in enumerate(most_listened, start=1):
            print(f"  {idx}. {rec.file_directory} ({rec.times_listened} plays)")

        print("\n— Most Skipped —")
        for idx, rec in enumerate(most_skipped, start=1):
            print(f"  {idx}. {rec.file_directory} ({rec.times_skipped} skips)")

        print("\n— Recently Played (UTC) —")
        if not recent:
            print("  No plays recorded yet.")
        else:
            for idx, rec in enumerate(recent, start=1):
                print(
                    f"  {idx}. {rec.file_directory} ({rec.last_listened_to})"
                )

    @registry.command(
        name="logs listening",
        usage="logs listening [limit]",
        description="Show recent entries from listening_log.",
        examples=("logs listening", "logs listening 10"),
        category="Library & Stats",
        accepts_args=True,
    )
    def cmd_logs_listening(ctx: CommandContext, args: str) -> None:
        if ctx.log_repo is None:
            print("Log repository unavailable.")
            return
        limit = int(args) if args.strip().isdigit() else 20
        entries = ctx.log_repo.get_listening_logs(limit=limit)
        print("\n— Listening Log (UTC) —")
        if not entries:
            print("  No listening entries recorded yet.")
            return
        for entry in entries:
            print(f"  [{entry.date_time}] {entry.song}")

    @registry.command(
        name="logs audit",
        usage="logs audit [limit]",
        description="Show recent user commands from audit_log.",
        examples=("logs audit", "logs audit 10"),
        category="Library & Stats",
        accepts_args=True,
    )
    def cmd_logs_audit(ctx: CommandContext, args: str) -> None:
        if ctx.log_repo is None:
            print("Log repository unavailable.")
            return
        limit = int(args) if args.strip().isdigit() else 20
        entries = ctx.log_repo.get_audit_logs(limit=limit)
        print("\n— Command Audit Log (UTC) —")
        if not entries:
            print("  No audit entries recorded yet.")
            return
        for entry in entries:
            action_label = "<space>" if entry.action == " " else entry.action
            print(f"  [{entry.date_time}] {action_label}")

    @registry.command(
        name="link -c -qr",
        usage="link -c -qr",
        description="Display a terminal QR code for the current song's source URL.",
        category="Downloads & Lyrics",
    )
    def cmd_link_qr(ctx: CommandContext, _args: str) -> None:
        if ctx.state.num_songs == 0:
            print("Queue is empty.")
            return
        filename = f"{ctx.config.default_directory}/{ctx.state.current_song()[0]}"
        song_pk = ctx.song_repo.find_song_id_from_name(filename)
        if not song_pk:
            print("Song not found in database!")
            return
        link = ctx.song_repo.find_download_link_from_pk(song_pk)

        if not link or link == "None":
            print("No download link found for this song!")
        else:
            create_qr_code(link)
