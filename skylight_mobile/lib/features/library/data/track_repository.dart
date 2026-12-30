import 'dart:io';

import 'package:path/path.dart' as path;
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

class TrackRepository {
  TrackRepository({
    required AppDatabase database,
    required Directory musicDirectory,
  }) : _database = database,
       _musicDirectory = musicDirectory;

  final AppDatabase _database;
  final Directory _musicDirectory;
  static const _uuid = Uuid();

  Future<Set<String>> _listExistingFilenames() async {
    if (!await _musicDirectory.exists()) {
      return const {};
    }
    final names = <String>{};
    await for (final entity in _musicDirectory.list(followLinks: false)) {
      if (entity is File) {
        names.add(path.basename(entity.path));
      }
    }
    return names;
  }

  Future<List<MusicTrack>> getTracks() async {
    final rows = await (await _database.database).rawQuery('''
      SELECT tracks.*,
             artists.name AS artist_name,
             albums.title AS album_title
      FROM tracks
      LEFT JOIN artists ON artists.id = tracks.artist_id
      LEFT JOIN albums ON albums.id = tracks.album_id
      WHERE tracks.deleted_at IS NULL
      ORDER BY tracks.normalized_title, tracks.id
    ''');

    final existingFiles = await _listExistingFilenames();
    final tracks = <MusicTrack>[];
    for (final row in rows) {
      final track = _fromRow(row);
      final available = existingFiles.contains(path.basename(track.storageKey));
      if (available != track.isAvailable) {
        await _setFileStatus(track.id, available ? 'available' : 'missing');
        tracks.add(
          MusicTrack(
            id: track.id,
            syncId: track.syncId,
            storageKey: track.storageKey,
            localPath: track.localPath,
            title: track.title,
            fileStatus: available ? 'available' : 'missing',
            contentSha256: track.contentSha256,
            artist: track.artist,
            album: track.album,
            durationMs: track.durationMs,
            trackNumber: track.trackNumber,
            discNumber: track.discNumber,
          ),
        );
      } else {
        tracks.add(track);
      }
    }
    return tracks;
  }

  Future<List<MusicTrack>> getTracksByIds(List<int> ids) async {
    if (ids.isEmpty) {
      return const [];
    }

    final placeholders = List.filled(ids.toSet().length, '?').join(', ');
    final uniqueIds = ids.toSet().toList(growable: false);
    final rows = await (await _database.database).rawQuery('''
      SELECT tracks.*,
             artists.name AS artist_name,
             albums.title AS album_title
      FROM tracks
      LEFT JOIN artists ON artists.id = tracks.artist_id
      LEFT JOIN albums ON albums.id = tracks.album_id
      WHERE tracks.id IN ($placeholders) AND tracks.deleted_at IS NULL
      ''', uniqueIds);
    final existingFiles = await _listExistingFilenames();
    final byId = <int, MusicTrack>{};
    for (final row in rows) {
      final track = _fromRow(row);
      final available = existingFiles.contains(path.basename(track.storageKey));
      if (available != track.isAvailable) {
        await _setFileStatus(track.id, available ? 'available' : 'missing');
        byId[track.id] = MusicTrack(
          id: track.id,
          syncId: track.syncId,
          storageKey: track.storageKey,
          localPath: track.localPath,
          title: track.title,
          fileStatus: available ? 'available' : 'missing',
          contentSha256: track.contentSha256,
          artist: track.artist,
          album: track.album,
          durationMs: track.durationMs,
          trackNumber: track.trackNumber,
          discNumber: track.discNumber,
        );
      } else {
        byId[track.id] = track;
      }
    }
    return ids
        .map((id) => byId[id])
        .whereType<MusicTrack>()
        .toList(growable: false);
  }

  Future<MusicTrack?> findByContentHash(String hash) async {
    final rows = await (await _database.database).rawQuery(
      '''
      SELECT tracks.*,
             artists.name AS artist_name,
             albums.title AS album_title
      FROM tracks
      LEFT JOIN artists ON artists.id = tracks.artist_id
      LEFT JOIN albums ON albums.id = tracks.album_id
      WHERE tracks.content_sha256 = ? AND tracks.deleted_at IS NULL
      LIMIT 1
      ''',
      [hash],
    );
    return rows.isEmpty ? null : _fromRow(rows.single);
  }

  Future<MusicTrack> insertImportedTrack({
    required String storageKey,
    required String contentSha256,
    required String title,
    String? artist,
    String? album,
    int? durationMs,
    int? trackNumber,
    int? discNumber,
  }) async {
    final db = await _database.database;
    final now = DateTime.now().toUtc().toIso8601String();

    return db.transaction((transaction) async {
      final artistId = await _findOrCreateArtist(transaction, artist, now);
      final albumId = await _findOrCreateAlbum(
        transaction,
        album,
        artistId,
        now,
      );
      final syncId = _uuid.v4();
      final trackId = await transaction.insert('tracks', {
        'sync_id': syncId,
        'storage_key': storageKey,
        'content_sha256': contentSha256,
        'title': title,
        'normalized_title': _normalize(title),
        'artist_id': artistId,
        'album_id': albumId,
        'file_status': 'available',
        'duration_ms': durationMs,
        'track_number': trackNumber,
        'disc_number': discNumber,
        'source_provider': 'local',
        'imported_at': now,
        'created_at': now,
        'updated_at': now,
      });

      return MusicTrack(
        id: trackId,
        syncId: syncId,
        storageKey: storageKey,
        localPath: path.join(_musicDirectory.path, storageKey),
        title: title,
        fileStatus: 'available',
        contentSha256: contentSha256,
        artist: artist,
        album: album,
        durationMs: durationMs,
        trackNumber: trackNumber,
        discNumber: discNumber,
      );
    });
  }

  Future<void> restoreFile(MusicTrack track, File source) async {
    final destination = File(track.localPath);
    await destination.parent.create(recursive: true);
    await source.copy(destination.path);
    await _setFileStatus(track.id, 'available');
  }

  MusicTrack _fromRow(Map<String, Object?> row) {
    return MusicTrack(
      id: row['id']! as int,
      syncId: row['sync_id']! as String,
      storageKey: row['storage_key']! as String,
      localPath: path.join(_musicDirectory.path, row['storage_key']! as String),
      title: row['title']! as String,
      fileStatus: row['file_status']! as String,
      contentSha256: row['content_sha256'] as String?,
      artist: row['artist_name'] as String?,
      album: row['album_title'] as String?,
      durationMs: row['duration_ms'] as int?,
      trackNumber: row['track_number'] as int?,
      discNumber: row['disc_number'] as int?,
    );
  }

  Future<int?> _findOrCreateArtist(
    DatabaseExecutor transaction,
    String? artist,
    String now,
  ) async {
    final name = _clean(artist);
    if (name == null) {
      return null;
    }
    final normalized = _normalize(name);
    await transaction.insert('artists', {
      'sync_id': _uuid.v4(),
      'name': name,
      'normalized_name': normalized,
      'created_at': now,
      'updated_at': now,
    }, conflictAlgorithm: ConflictAlgorithm.ignore);
    final rows = await transaction.query(
      'artists',
      columns: ['id'],
      where: 'normalized_name = ?',
      whereArgs: [normalized],
      limit: 1,
    );
    return rows.single['id']! as int;
  }

  Future<int?> _findOrCreateAlbum(
    DatabaseExecutor transaction,
    String? album,
    int? artistId,
    String now,
  ) async {
    final title = _clean(album);
    if (title == null) {
      return null;
    }
    final normalized = _normalize(title);
    final where = artistId == null
        ? 'normalized_title = ? AND artist_id IS NULL'
        : 'normalized_title = ? AND artist_id = ?';
    final whereArgs = artistId == null ? [normalized] : [normalized, artistId];
    final existing = await transaction.query(
      'albums',
      columns: ['id'],
      where: where,
      whereArgs: whereArgs,
      limit: 1,
    );
    if (existing.isNotEmpty) {
      return existing.single['id']! as int;
    }

    return transaction.insert('albums', {
      'sync_id': _uuid.v4(),
      'title': title,
      'normalized_title': normalized,
      'artist_id': artistId,
      'created_at': now,
      'updated_at': now,
    });
  }

  Future<void> _setFileStatus(int trackId, String status) async {
    await (await _database.database).update(
      'tracks',
      {
        'file_status': status,
        'updated_at': DateTime.now().toUtc().toIso8601String(),
      },
      where: 'id = ?',
      whereArgs: [trackId],
    );
  }

  static String _normalize(String value) =>
      value.trim().toLowerCase().replaceAll(RegExp(r'\s+'), ' ');

  static String? _clean(String? value) {
    final cleaned = value?.trim();
    return cleaned == null || cleaned.isEmpty ? null : cleaned;
  }
}
