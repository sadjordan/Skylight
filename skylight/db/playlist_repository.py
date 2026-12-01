"""Repository and state manager for ``playlist`` database operations."""

from __future__ import annotations

import datetime

from skylight.db.database import Database
from skylight.services.search import search_query


class PlaylistRepository:
    """Encapsulates queries and mutations for the ``playlist`` table."""

    def __init__(self, db: Database, default_playlist: str = "default") -> None:
        self.db = db
        self.default_playlist = default_playlist
        self.selected_playlist: str = "None"

    def create_playlists(self, playlist_name: str) -> None:
        """Create a new playlist row with initialized counters."""
        created_time = datetime.datetime.now(datetime.UTC).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO playlist (
                    playlist_name,
                    playlist_created_on,
                    playlist_switched_to,
                    playlist_songs_listened
                )
                VALUES (?, ?, ?, ?)
                """,
                (playlist_name, created_time, 0, 0),
            )
            print(f"Playlist {playlist_name} successfully created!")
            conn.commit()

    def selection_check(self) -> bool:
        """Return ``True`` when no playlist is currently selected for editing."""
        return self.selected_playlist == "None"

    def playlist_list(self) -> list[str]:
        """Return names of all non-deleted playlists."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_name FROM playlist
                WHERE deleted = 0
                """
            )
            return [row[0] for row in cursor.fetchall()]

    def playlist_search(self, playlist_query: str) -> str | None:
        """Fuzzy-search active playlists by name."""
        playlists = self.playlist_list()
        return search_query(playlist_query, playlists)

    def universal_playlist(self) -> None:
        """Ensure the universal default playlist exists and includes all songs."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT EXISTS(
                    SELECT 1 FROM playlist WHERE playlist_name = ?
                )
                """,
                (self.default_playlist,),
            )
            result = cursor.fetchall()[0][0]
            if result == 0:
                self.create_playlists(self.default_playlist)

                cursor.execute("SELECT song_id FROM allsongs")
                song_pks = [str(row[0]) for row in cursor.fetchall()]
                pk_string = "".join(f"{pk}," for pk in song_pks)

                cursor.execute(
                    """
                    UPDATE playlist
                    SET playlist_song = ?
                    WHERE playlist_name = ?
                    """,
                    (pk_string, self.default_playlist),
                )
            conn.commit()

    def select_playlist(self, playlist_name: str) -> None:
        """Select a playlist for editing using fuzzy search."""
        match = self.playlist_search(playlist_name)
        if match:
            self.selected_playlist = match
            print(f"{self.selected_playlist} has been selected!")
        else:
            print("Unable to find playlist")

    def add_song(self, song: str) -> None:
        """Append ``song`` (by exact ``file_directory``) to the selected playlist."""
        if self.selection_check():
            print("No playlist selected!")
            return

        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT song_id FROM allsongs
                WHERE file_directory = ?
                """,
                (song,),
            )
            song_pk = str(cursor.fetchall()[0][0])

            cursor.execute(
                """
                SELECT playlist_song FROM playlist
                WHERE playlist_name = ?
                """,
                (self.selected_playlist,),
            )
            playlist_songs = cursor.fetchall()[0][0]
            if playlist_songs is None:
                playlist_songs = ""

            playlist_songs = playlist_songs + song_pk + ","

            cursor.execute(
                """
                UPDATE playlist
                SET playlist_song = ?
                WHERE playlist_name = ?
                """,
                (playlist_songs, self.selected_playlist),
            )
            conn.commit()

    def delete_song(self, song_path: str) -> None:
        """Remove ``song_path`` from the selected playlist."""
        if self.selection_check():
            print("No playlist selected!")
            return

        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT song_id FROM allsongs
                WHERE file_directory = ?
                """,
                (song_path,),
            )
            try:
                song_pk = str(cursor.fetchall()[0][0])
            except Exception:
                print("Song not found in playlist")
                song_pk = ""

            cursor.execute(
                """
                SELECT playlist_song FROM playlist
                WHERE playlist_name = ?
                """,
                (self.selected_playlist,),
            )
            playlist_songs = cursor.fetchall()[0][0]
            if playlist_songs is None:
                print("There are no songs in the playlist!")
                return

            print(f"playlist_songs = {playlist_songs}")
            # BUG (preserved from original): misses the first ID when no leading comma exists.
            playlist_songs = playlist_songs.replace(f",{song_pk},", ",")
            print(f"playlist_songs2 = {playlist_songs}")

            cursor.execute(
                """
                UPDATE playlist
                SET playlist_song = ?
                WHERE playlist_name = ?
                """,
                (playlist_songs, self.selected_playlist),
            )
            conn.commit()

    def add_playlist_description(self) -> None:
        """Interactively prompt for and update the selected playlist description."""
        editing = False
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_description FROM playlist
                WHERE playlist_name = ?
                """,
                (self.selected_playlist,),
            )
            playlist_description = cursor.fetchall()[0][0]

            if playlist_description:
                print(
                    f"Current playlist description for {self.selected_playlist}:"
                )
                print(playlist_description)
                print("—————————————————————————————————————————————")
                editing_question = input(
                    "Would you like to edit the description or start from scratch? "
                    "(yes/no for editing)"
                )
                # BUG (preserved from original): `or "y"` is always truthy.
                if editing_question.lower() == "yes" or "y":
                    editing = True
                    print("You are now in Edit mode")
                else:
                    editing = False

            if editing is True:
                print("Editing feature in development")
                return

            description = input(
                "Write your new description below, click enter to submit: \n"
            )
            confirmation = input(
                "Confirm you would like to set the following as your new "
                f"playlist description (yes/no) \n {description} \n"
            )

            # BUG (preserved from original): `.lower` without `()` + `or "y"`.
            if confirmation.lower == "yes" or "y":
                cursor.execute(
                    """
                    UPDATE playlist
                    SET playlist_description = ?
                    WHERE playlist_name = ?
                    """,
                    (description, self.selected_playlist),
                )
                print("Playlist description updated!")
            else:
                print("Operation Cancelled")
                return

            conn.commit()

    def display_playlist_description(self) -> str | None:
        """Return the stored description for the currently selected playlist."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_description FROM playlist
                WHERE playlist_name = ?
                """,
                (self.selected_playlist,),
            )
            return cursor.fetchall()[0][0]

    def delete_playlist(self) -> None:
        """Soft-delete the currently selected playlist after confirmation."""
        confirmation = input(
            f"\nAre you sure you want to delete {self.selected_playlist} (yes/no)? \n"
        )
        # BUG (preserved from original): `("yes" or "y")` evaluates to `"yes"`.
        if confirmation.lower() not in ("yes" or "y"):
            return

        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE playlist
                SET deleted = 1
                WHERE playlist_name = ?
                """,
                (self.selected_playlist,),
            )
            conn.commit()

        self.selected_playlist = "None"
        print("Playlist deleted")

    def get_playlist_song_paths(self, playlist_name: str) -> list[str]:
        """Return ordered ``file_directory`` paths for all songs in ``playlist_name``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_song FROM playlist
                WHERE playlist_name = ?
                """,
                (playlist_name,),
            )
            song_pk = cursor.fetchall()[0][0]

            pk_list = song_pk.split(",")
            pk_list.pop()

            placeholders = ",".join("(?, ?)" for _ in pk_list)
            sql = f"""
            WITH ids(id, ord) AS (VALUES {placeholders})
            SELECT a.file_directory
            FROM allsongs AS a
            JOIN ids ON a.song_id = ids.id
            ORDER BY ids.ord;
            """
            params: list[object] = []
            for i, pk in enumerate(pk_list):
                params.extend((pk, i))

            cursor.execute(sql, params)
            return [row[0] for row in cursor.fetchall()]
