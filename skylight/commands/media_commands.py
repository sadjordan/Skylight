"""YouTube download, lyrics, and QR code command handlers."""

from __future__ import annotations

from skylight.commands.registry import CommandContext, CommandRegistry
from skylight.services.qrcode_service import create_qr_code
from skylight.services.search import search_song


def register_media_commands(registry: CommandRegistry) -> None:
    """Register download, lyrics, and link-sharing commands."""

    @registry.command(
        name="query",
        usage="query <search_term>",
        description="Search YouTube and optionally download a track.",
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

        top_video = results["result"][0]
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
                for count, video in enumerate(results["result"], start=1):
                    print(f"{count}.\t{video['title']}")
                    print(video["link"] + "\n")
                    print("To select a video for download, use query [list position]")
            elif response.startswith("query "):
                print("Unknown command, please enter a valid command")
            elif response.isdigit():
                index = int(response) - 1
                temp = results["result"][index]
                selected_video = [temp["title"], temp["link"]]

            response = input(
                "Would you like to download the selected video "
                f"({selected_video[0]})? \n"
            )

        if response.lower() == "yes":
            ctx.downloader.download_audio_and_register(
                selected_video[1], selected_video[0]
            )
        else:
            print("Operation cancelled")

    @registry.command(
        name="download",
        usage="download <url>",
        description="Download an MP3 directly from a YouTube URL.",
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
        name="lyrics",
        usage="lyrics",
        description="Display stored lyrics for the current song.",
        category="Downloads & Lyrics",
    )
    def cmd_lyrics(ctx: CommandContext, _args: str) -> None:
        song_filename = ctx.state.current_song()[0]
        ctx.lyrics_service.display_lyrics(song_filename)

    @registry.command(
        name="lyrics -c",
        usage="lyrics -c",
        description="Fetch and save lyrics for the currently playing song.",
        category="Downloads & Lyrics",
    )
    def cmd_lyrics_current(ctx: CommandContext, _args: str) -> None:
        song_filename = ctx.state.current_song()[0]
        ctx.lyrics_service.song_name_artist_extraction(song_filename)

    @registry.command(
        name="lyrics search",
        usage="lyrics search <song_query>",
        description="Search for a song and fetch its lyrics.",
        category="Downloads & Lyrics",
        accepts_args=True,
    )
    def cmd_lyrics_search(ctx: CommandContext, args: str) -> None:
        lyrics_query = args
        print(lyrics_query)

        while True:
            if lyrics_query == "x":
                print("Operation Cancelled")
                break
            song_directory = search_song(
                lyrics_query, ctx.state, threshold=ctx.config.fuzzy_threshold
            )
            if song_directory is None:
                lyrics_query = input(
                    "Unable to find song, please enter the song you want "
                    "lyrics for (enter x to quit): "
                )
            else:
                print(song_directory)
                confirmation = input(
                    f"Find lyrics for {song_directory}? (yes/no) \n"
                )
                if confirmation.lower() == "yes":
                    ctx.lyrics_service.song_name_artist_extraction(
                        song_directory
                    )
                    break
                print("Operation Cancelled")
                break

    @registry.command(
        name="link -c -qr",
        usage="link -c -qr",
        description="Display a terminal QR code for the current song's source URL.",
        category="Downloads & Lyrics",
    )
    def cmd_link_qr(ctx: CommandContext, _args: str) -> None:
        filename = f"{ctx.config.default_directory}/{ctx.state.current_song()[0]}"
        song_pk = ctx.song_repo.find_song_id_from_name(filename)
        link = ctx.song_repo.find_download_link_from_pk(song_pk)

        if link == "None":
            print("No download link found for this song!")
        else:
            create_qr_code(link)

