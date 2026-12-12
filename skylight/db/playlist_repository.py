"""Repository and state manager for ``playlist`` database operations."""

from __future__ import annotations

from dataclasses import dataclass

from skylight.cli_helpers import edit_text_in_editor, prompt_yes_no
from skylight.db.database import Database, utc_now_str
from skylight.services.search import search_query


@dataclass(frozen=True)
class PlaylistInfo:
    """Metadata summary for a playlist or album row."""

    playlist_id: int
    playlist_name: str
    description: str | None
    created_on: str
    switched_to: int
    songs_listened: int
    last_accessed: str | None
    song_count: int
    smart_queue_enabled: bool = False
    playlist_type: str = "playlist"
    artist_name: str | None = None
    album_download_error: bool = False
    album_tracks_json: str | None = None


def parse_song_ids(raw: str | None) -> list[str]:
    """Parse comma-delimited ``playlist_song`` string into ordered IDs."""
    if not raw:
        return []
    return [item for item in raw.split(",") if item]


def serialize_song_ids(ids: list[str]) -> str:
    """Serialize ordered song IDs back into Skylight's comma-terminated format."""
    if not ids:
        return ""
    return ",".join(ids) + ","


class PlaylistRepository:
    """Encapsulates queries and mutations for the ``playlist`` table."""

    def __init__(self, db: Database, default_playlist: str = "default") -> None:
        self.db = db
        self.default_playlist = default_playlist
        self.selected_playlist: str = "None"

    def create_playlists(
        self,
        playlist_name: str,
        *,
        smart_queue_enabled: bool = False,
        playlist_type: str = "playlist",
        artist_name: str | None = None,
    ) -> None:
        """Create a new playlist (or album) row with initialized counters."""
        created_time = utc_now_str()
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO playlist (
                    playlist_name,
                    playlist_created_on,
                    playlist_switched_to,
                    playlist_songs_listened,
                    smart_queue_enabled,
                    playlist_type,
                    artist_name
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    playlist_name,
                    created_time,
                    0,
                    0,
                    1 if smart_queue_enabled else 0,
                    playlist_type,
                    artist_name,
                ),
            )
            label = "Album" if playlist_type == "album" else "Playlist"
            print(f"{label} {playlist_name} successfully created!")
            conn.commit()

    def selection_check(self) -> bool:
        """Return ``True`` when no playlist is currently selected for editing."""
        return self.selected_playlist == "None"

    def playlist_list(self) -> list[str]:
        """Return names of all non-deleted user playlists (excluding albums)."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_name FROM playlist
                WHERE deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = 'playlist'
                """
            )
            return [row[0] for row in cursor.fetchall()]

    def playlist_search(self, playlist_query: str) -> str | None:
        """Fuzzy-search active user playlists by name."""
        playlists = self.playlist_list()
        return search_query(playlist_query, playlists)

    def album_list(self) -> list[tuple[str, str | None]]:
        """Return ``(album_name, artist_name)`` pairs for all non-deleted albums."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_name, artist_name FROM playlist
                WHERE deleted = 0 AND playlist_type = 'album'
                ORDER BY playlist_id ASC
                """
            )
            return [(row[0], row[1]) for row in cursor.fetchall()]

    def album_search(self, album_query: str) -> str | None:
        """Fuzzy-search active albums by name (or ``artist - album``)."""
        albums = self.album_list()
        if not albums:
            return None
        album_names = [name for name, _artist in albums]
        match = search_query(album_query, album_names)
        if match:
            return match

        labeled: dict[str, str] = {}
        for name, artist in albums:
            if artist:
                labeled[f"{artist} - {name}"] = name
        if labeled:
            matched_label = search_query(album_query, list(labeled.keys()))
            if matched_label:
                return labeled[matched_label]
        return None

    def create_album(
        self,
        album_name: str,
        artist_name: str | None,
        song_ids: list[str],
        description: str | None = None,
        *,
        album_download_error: bool = False,
        album_tracks_json: str | None = None,
    ) -> None:
        """Save an ordered album into ``playlist`` with ``playlist_type='album'``."""
        created_time = utc_now_str()
        pk_string = serialize_song_ids(song_ids)
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_id FROM playlist
                WHERE playlist_name = ? AND playlist_type = 'album' AND deleted = 0
                """,
                (album_name,),
            )
            existing = cursor.fetchone()
            if existing is not None:
                cursor.execute(
                    """
                    UPDATE playlist
                    SET playlist_song = ?,
                        artist_name = COALESCE(?, artist_name),
                        playlist_description = COALESCE(?, playlist_description),
                        smart_queue_enabled = 0,
                        album_download_error = ?,
                        album_tracks_json = COALESCE(?, album_tracks_json)
                    WHERE playlist_id = ?
                    """,
                    (
                        pk_string,
                        artist_name,
                        description,
                        int(album_download_error),
                        album_tracks_json,
                        existing[0],
                    ),
                )
                result_label = "updated"
            else:
                cursor.execute(
                    """
                    INSERT INTO playlist (
                        playlist_name,
                        playlist_song,
                        playlist_description,
                        playlist_created_on,
                        playlist_switched_to,
                        playlist_songs_listened,
                        smart_queue_enabled,
                        playlist_type,
                        artist_name,
                        album_download_error,
                        album_tracks_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'album', ?, ?, ?)
                    """,
                    (
                        album_name,
                        pk_string,
                        description,
                        created_time,
                        0,
                        0,
                        0,
                        artist_name,
                        int(album_download_error),
                        album_tracks_json,
                    ),
                )
                result_label = "successfully created"
            incomplete_label = (
                " (download incomplete)" if album_download_error else ""
            )
            print(
                f"Album {album_name} {result_label} with {len(song_ids)} "
                f"track(s){incomplete_label}!"
            )
            conn.commit()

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
            result = cursor.fetchone()[0]
            if result == 0:
                self.create_playlists(
                    self.default_playlist, smart_queue_enabled=True
                )

                cursor.execute("SELECT song_id FROM allsongs")
                song_pks = [str(row[0]) for row in cursor.fetchall()]
                pk_string = serialize_song_ids(song_pks)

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

    def add_song(self, song: str) -> bool:
        """Append ``song`` to the selected playlist unless already present."""
        if self.selection_check():
            print("No playlist selected!")
            return False

        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT song_id FROM allsongs
                WHERE file_directory = ?
                """,
                (song,),
            )
            song_row = cursor.fetchone()
            if song_row is None:
                print("Song not found in database!")
                return False
            song_pk = str(song_row[0])

            cursor.execute(
                """
                SELECT playlist_song FROM playlist
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = 'playlist'
                """,
                (self.selected_playlist,),
            )
            pl_row = cursor.fetchone()
            if pl_row is None:
                print("Selected playlist was not found!")
                return False

            ids = parse_song_ids(pl_row[0])
            if song_pk in ids:
                print(
                    f"Song is already in playlist '{self.selected_playlist}'!"
                )
                return False

            ids.append(song_pk)
            cursor.execute(
                """
                UPDATE playlist
                SET playlist_song = ?
                WHERE playlist_name = ?
                  AND COALESCE(playlist_type, 'playlist') = 'playlist'
                """,
                (serialize_song_ids(ids), self.selected_playlist),
            )
            conn.commit()
        return True

    def delete_song(self, song_path: str) -> bool:
        """Remove ``song_path`` from the selected playlist."""
        if self.selection_check():
            print("No playlist selected!")
            return False

        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT song_id FROM allsongs
                WHERE file_directory = ?
                """,
                (song_path,),
            )
            song_row = cursor.fetchone()
            if song_row is None:
                print("Song not found in playlist")
                return False
            song_pk = str(song_row[0])

            cursor.execute(
                """
                SELECT playlist_song FROM playlist
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = 'playlist'
                """,
                (self.selected_playlist,),
            )
            pl_row = cursor.fetchone()
            ids = parse_song_ids(pl_row[0] if pl_row else None)
            if not ids:
                print("There are no songs in the playlist!")
                return False

            if song_pk not in ids:
                print("Song not found in playlist")
                return False

            updated_ids = [pk for pk in ids if pk != song_pk]
            cursor.execute(
                """
                UPDATE playlist
                SET playlist_song = ?
                WHERE playlist_name = ?
                  AND COALESCE(playlist_type, 'playlist') = 'playlist'
                """,
                (serialize_song_ids(updated_ids), self.selected_playlist),
            )
            conn.commit()
        return True

    def update_playlist_description(
        self, playlist_name: str, description: str
    ) -> None:
        """Persist a playlist description directly."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE playlist
                SET playlist_description = ?
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = 'playlist'
                """,
                (description, playlist_name),
            )
            conn.commit()

    def add_playlist_description(self) -> None:
        """Interactively add, replace, append, or edit the selected playlist description."""
        if self.selection_check():
            print("No playlist selected!")
            return

        current_description = self.display_playlist_description()
        new_description: str | None = None

        if current_description:
            print(f"Current playlist description for {self.selected_playlist}:")
            print(current_description)
            print("—————————————————————————————————————————————")
            mode = (
                input(
                    "Choose action: (r)eplace, (a)ppend, (e)dit in $EDITOR, "
                    "or (c)ancel: "
                )
                .strip()
                .lower()
            )
            if mode in ("c", "cancel", ""):
                print("Operation Cancelled")
                return
            if mode in ("r", "replace"):
                new_description = input(
                    "Write your new description below, press Enter to submit:\n"
                )
            elif mode in ("a", "append"):
                addition = input(
                    "Write text to append below, press Enter to submit:\n"
                )
                new_description = f"{current_description}\n{addition}"
            elif mode in ("e", "edit"):
                new_description = edit_text_in_editor(current_description)
                if new_description is None:
                    print("Operation Cancelled")
                    return
            else:
                print("Unknown option; operation cancelled.")
                return
        else:
            new_description = input(
                "Write your new description below, press Enter to submit:\n"
            )

        if prompt_yes_no(
            "Confirm you would like to set the following as your new playlist "
            f"description (yes/no):\n{new_description}\n"
        ):
            self.update_playlist_description(
                self.selected_playlist, new_description
            )
            print("Playlist description updated!")
        else:
            print("Operation Cancelled")

    def display_playlist_description(self) -> str | None:
        """Return the stored description for the currently selected playlist."""
        if self.selection_check():
            print("No playlist selected!")
            return None

        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_description FROM playlist
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = 'playlist'
                """,
                (self.selected_playlist,),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return row[0]

    def delete_playlist(self) -> None:
        """Soft-delete the currently selected playlist after confirmation."""
        if self.selection_check():
            print("No playlist selected!")
            return

        if not prompt_yes_no(
            f"\nAre you sure you want to delete {self.selected_playlist} (yes/no)?\n"
        ):
            print("Operation Cancelled")
            return

        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE playlist
                SET deleted = 1
                WHERE playlist_name = ?
                  AND COALESCE(playlist_type, 'playlist') = 'playlist'
                """,
                (self.selected_playlist,),
            )
            conn.commit()

        self.selected_playlist = "None"
        print("Playlist deleted")

    def get_playlist_song_paths(
        self, playlist_name: str, *, playlist_type: str = "playlist"
    ) -> list[str]:
        """Return ordered ``file_directory`` paths for all songs in ``playlist_name``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_song FROM playlist
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = ?
                """,
                (playlist_name, playlist_type),
            )
            row = cursor.fetchone()
            if row is None:
                return []

            pk_list = parse_song_ids(row[0])
            if not pk_list:
                return []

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
            return [r[0] for r in cursor.fetchall()]

    def record_playlist_switch(
        self,
        playlist_name: str,
        timestamp: str | None = None,
        *,
        playlist_type: str = "playlist",
    ) -> None:
        """Increment ``playlist_switched_to`` and update ``playlist_last_accessed``."""
        stamped_at = timestamp or utc_now_str()
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE playlist
                SET playlist_switched_to = COALESCE(playlist_switched_to, 0) + 1,
                    playlist_last_accessed = ?
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = ?
                """,
                (stamped_at, playlist_name, playlist_type),
            )
            conn.commit()

    def increment_playlist_songs_listened(
        self, playlist_name: str, *, playlist_type: str = "playlist"
    ) -> None:
        """Increment ``playlist_songs_listened`` when a song completes."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE playlist
                SET playlist_songs_listened = COALESCE(playlist_songs_listened, 0) + 1
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = ?
                """,
                (playlist_name, playlist_type),
            )
            conn.commit()

    def is_smart_queue_enabled(
        self, playlist_name: str, *, playlist_type: str = "playlist"
    ) -> bool:
        """Return ``True`` if smart dynamic queuing is enabled for ``playlist_name``."""
        if playlist_type == "album":
            return False
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT COALESCE(smart_queue_enabled, 0)
                FROM playlist
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = ?
                """,
                (playlist_name, playlist_type),
            )
            row = cursor.fetchone()
        return bool(row and row[0])

    def set_smart_queue_enabled(
        self,
        playlist_name: str,
        enabled: bool,
        *,
        playlist_type: str = "playlist",
    ) -> bool:
        """Enable or disable smart dynamic queuing for ``playlist_name``."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE playlist
                SET smart_queue_enabled = ?
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = ?
                """,
                (1 if enabled else 0, playlist_name, playlist_type),
            )
            updated = cursor.rowcount
            conn.commit()
        return updated > 0

    def get_playlist_info(
        self, playlist_name: str, *, playlist_type: str = "playlist"
    ) -> PlaylistInfo | None:
        """Return metadata summary for ``playlist_name`` (or album)."""
        with self.db.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT playlist_id, playlist_name, playlist_description,
                       playlist_created_on, playlist_switched_to,
                       playlist_songs_listened, playlist_last_accessed,
                       playlist_song, COALESCE(smart_queue_enabled, 0),
                       COALESCE(playlist_type, 'playlist'), artist_name,
                       COALESCE(album_download_error, 0), album_tracks_json
                FROM playlist
                WHERE playlist_name = ? AND deleted = 0
                  AND COALESCE(playlist_type, 'playlist') = ?
                """,
                (playlist_name, playlist_type),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return PlaylistInfo(
            playlist_id=row[0],
            playlist_name=row[1],
            description=row[2],
            created_on=row[3],
            switched_to=row[4],
            songs_listened=row[5],
            last_accessed=row[6],
            song_count=len(parse_song_ids(row[7])),
            smart_queue_enabled=bool(row[8]),
            playlist_type=row[9],
            artist_name=row[10],
            album_download_error=bool(row[11]),
            album_tracks_json=row[12],
        )
