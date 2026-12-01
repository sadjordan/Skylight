"""Repository for ``allsongs`` database operations."""

from __future__ import annotations

import os
from urllib.parse import unquote

from skylight.db.database import Database


class SongRepository:
    """Encapsulates queries and mutations for the ``allsongs`` table."""

    def __init__(self, db: Database, default_playlist: str = "default") -> None:
        self.db = db
        self.default_playlist = default_playlist

    def database_check(self, music_dir: str, num_songs: int) -> None:
        """Scan ``music_dir`` for MP3 files and check against ``allsongs``.

        Note: Preserves legacy loop/condition behavior from ``The_Skylight.py``
        (see Known Bugs in ``ARCHITECTURE.md``).
        """
        songs = [f for f in os.listdir(music_dir) if f.endswith(".mp3")]
        file_directory = [
            os.path.join(music_dir, unquote(song)) for song in songs
        ]

        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT file_directory FROM allsongs")
            db_file_list = [row[0] for row in cursor.fetchall()]

            added_count = 0
            # BUG (preserved from original): iterates `num_songs` (0 at startup)
            # and checks membership of the whole `file_directory` list.
            for _i in range(num_songs):
                if file_directory not in db_file_list:
                    cursor.execute(
                        """
                        INSERT INTO allsongs (file_directory)
                        VALUES (?)
                        """,
                        (file_directory,),
                    )
                    self.add_song_to_default_playlist(file_directory)
                    added_count += 1

            print(f"Songs added to database {added_count}")
            conn.commit()

    def add_song_to_default_playlist(self, file_directory: str) -> None:
        """Append a song's primary key to the default playlist string."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT song_id FROM allsongs
                WHERE file_directory = ?
                """,
                (file_directory,),
            )
            song_pk = str(cursor.fetchall()[0][0])

            cursor.execute(
                """
                SELECT playlist_song FROM playlist
                WHERE playlist_name = ?
                """,
                (self.default_playlist,),
            )
            playlist_songs = cursor.fetchall()[0][0]
            if playlist_songs is None:
                playlist_songs = ""
            print(f"playlist_songs = {playlist_songs}")

            playlist_songs = playlist_songs + song_pk + ","
            print(f"playlist_songs2 = {playlist_songs}")

            cursor.execute(
                """
                UPDATE playlist
                SET playlist_song = ?
                WHERE playlist_name = ?
                """,
                (playlist_songs, self.default_playlist),
            )
            conn.commit()

    def add_downloaded_song(self, file_path: str, download_link: str) -> None:
        """Insert a downloaded song record and append it to the default playlist."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO allsongs (file_directory, downloaded_from)
                VALUES (?, ?)
                """,
                (file_path, download_link),
            )
            conn.commit()

        self.add_song_to_default_playlist(file_path)

    def update_artist_and_song(
        self, file_directory: str, artist_name: str, song_name: str
    ) -> None:
        """Update extracted artist and song title metadata for a file path."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE allsongs
                SET artist_name = ?, song_name = ?
                WHERE file_directory = ?
                """,
                (artist_name, song_name, file_directory),
            )
            conn.commit()

    def update_lyrics(self, file_directory: str, lyrics: str) -> None:
        """Persist fetched lyrics for ``file_directory``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE allsongs
                SET lyrics = ?
                WHERE file_directory = ?
                """,
                (lyrics, file_directory),
            )
            conn.commit()

    def get_lyrics(self, file_directory: str) -> str | None:
        """Fetch stored lyrics for ``file_directory``, or ``None`` if absent."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT lyrics FROM allsongs
                WHERE file_directory = ?
                """,
                (file_directory,),
            )
            result = cursor.fetchall()

        if result and result[0]:
            return result[0][0]
        return None

    def find_song_id_from_name(self, file_directory: str) -> str:
        """Look up ``song_id`` string by exact ``file_directory``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT song_id FROM allsongs
                WHERE file_directory = ?
                """,
                (file_directory,),
            )
            song_pk = str(cursor.fetchall()[0][0])
        return song_pk

    def find_download_link_from_pk(self, song_pk: str) -> str:
        """Look up ``downloaded_from`` URL string by ``song_id``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT downloaded_from FROM allsongs
                WHERE song_id = ?
                """,
                (song_pk,),
            )
            link = str(cursor.fetchall()[0][0])
        return link

