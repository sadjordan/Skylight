import 'dart:io';

import 'package:path/path.dart' as path;
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/albums/domain/album.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';

class AlbumRepository {
  const AlbumRepository(this._database, {this.musicDirectory});

  final Future<AppDatabase> _database;
  final Future<Directory>? musicDirectory;

  Future<List<Album>> getAlbums() async {
    final db = await (await _database).database;
    final rows = await db.rawQuery('''
      SELECT albums.*,
             artists.name AS artist_name,
             COUNT(tracks.id) AS track_count,
             COALESCE(SUM(tracks.duration_ms), 0) AS duration_ms
      FROM albums
      LEFT JOIN artists ON artists.id = albums.artist_id
      LEFT JOIN tracks ON tracks.album_id = albums.id
        AND tracks.deleted_at IS NULL
      GROUP BY albums.id
      HAVING track_count > 0
      ORDER BY albums.normalized_title, albums.id
    ''');
    return rows.map(_fromRow).toList(growable: false);
  }

  Future<Album?> getAlbumBySyncId(String syncId) async {
    final db = await (await _database).database;
    final rows = await db.rawQuery(
      '''
      SELECT albums.*,
             artists.name AS artist_name,
             COUNT(tracks.id) AS track_count,
             COALESCE(SUM(tracks.duration_ms), 0) AS duration_ms
      FROM albums
      LEFT JOIN artists ON artists.id = albums.artist_id
      LEFT JOIN tracks ON tracks.album_id = albums.id
        AND tracks.deleted_at IS NULL
      WHERE albums.sync_id = ?
      GROUP BY albums.id
      LIMIT 1
      ''',
      [syncId],
    );
    return rows.isEmpty ? null : _fromRow(rows.single);
  }

  Future<List<MusicTrack>> getAlbumTracks(int albumId) async {
    final db = await (await _database).database;
    final baseDir = musicDirectory != null ? await musicDirectory! : null;
    final rows = await db.rawQuery(
      '''
      SELECT tracks.*,
             artists.name AS artist_name,
             albums.title AS album_title
      FROM tracks
      LEFT JOIN artists ON artists.id = tracks.artist_id
      LEFT JOIN albums ON albums.id = tracks.album_id
      WHERE tracks.album_id = ? AND tracks.deleted_at IS NULL
      ORDER BY COALESCE(tracks.disc_number, 1),
               COALESCE(tracks.track_number, 999999),
               tracks.normalized_title,
               tracks.id
      ''',
      [albumId],
    );
    return rows
        .map((row) {
          final storageKey = row['storage_key']! as String;
          final localPath = baseDir != null
              ? path.join(baseDir.path, storageKey)
              : storageKey;
          return MusicTrack(
            id: row['id']! as int,
            syncId: row['sync_id']! as String,
            storageKey: storageKey,
            localPath: localPath,
            title: row['title']! as String,
            fileStatus: row['file_status']! as String,
            contentSha256: row['content_sha256'] as String?,
            artist: row['artist_name'] as String?,
            album: row['album_title'] as String?,
            durationMs: row['duration_ms'] as int?,
            trackNumber: row['track_number'] as int?,
            discNumber: row['disc_number'] as int?,
          );
        })
        .toList(growable: false);
  }

  static Album _fromRow(Map<String, Object?> row) {
    return Album(
      id: row['id']! as int,
      syncId: row['sync_id']! as String,
      title: row['title']! as String,
      artistName: row['artist_name'] as String?,
      releaseYear: row['release_year'] as int?,
      artworkUri: row['artwork_uri'] as String?,
      trackCount: row['track_count']! as int,
      durationMs: row['duration_ms']! as int,
    );
  }
}
