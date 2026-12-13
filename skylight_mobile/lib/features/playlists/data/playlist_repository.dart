import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/playlists/domain/playlist.dart';
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

class PlaylistRepository {
  const PlaylistRepository(this._database);

  final Future<AppDatabase> _database;
  static const _uuid = Uuid();

  Future<List<Playlist>> getPlaylists() async {
    final db = await (await _database).database;
    final rows = await db.rawQuery('''
      SELECT playlists.*,
             COUNT(playlist_tracks.track_id) AS track_count,
             COALESCE(SUM(tracks.duration_ms), 0) AS duration_ms
      FROM playlists
      LEFT JOIN playlist_tracks ON playlist_tracks.playlist_id = playlists.id
      LEFT JOIN tracks ON tracks.id = playlist_tracks.track_id
      WHERE playlists.deleted_at IS NULL
      GROUP BY playlists.id
      ORDER BY playlists.normalized_name, playlists.id
    ''');
    return rows.map(_fromRow).toList(growable: false);
  }

  Future<Playlist> createPlaylist(
    String name, {
    String description = '',
  }) async {
    final cleanName = _cleanName(name);
    final normalizedName = _normalize(cleanName);
    final db = await (await _database).database;
    final now = _now();
    final syncId = _uuid.v4();

    await db.transaction((transaction) async {
      await _ensureUniqueName(transaction, normalizedName);
      await transaction.insert('playlists', {
        'sync_id': syncId,
        'name': cleanName,
        'normalized_name': normalizedName,
        'description': description.trim(),
        'created_at': now,
        'updated_at': now,
      });
    });

    return _getBySyncId(syncId);
  }

  Future<void> updatePlaylist(
    String syncId, {
    required String name,
    required String description,
  }) async {
    final cleanName = _cleanName(name);
    final normalizedName = _normalize(cleanName);
    final db = await (await _database).database;
    await db.transaction((transaction) async {
      final playlistId = await _requirePlaylistId(transaction, syncId);
      await _ensureUniqueName(
        transaction,
        normalizedName,
        excludingId: playlistId,
      );
      await transaction.update(
        'playlists',
        {
          'name': cleanName,
          'normalized_name': normalizedName,
          'description': description.trim(),
          'updated_at': _now(),
        },
        where: 'id = ?',
        whereArgs: [playlistId],
      );
    });
  }

  Future<void> deletePlaylist(String syncId) async {
    final db = await (await _database).database;
    await db.transaction((transaction) async {
      final playlistId = await _requirePlaylistId(transaction, syncId);
      await transaction.delete(
        'playlists',
        where: 'id = ?',
        whereArgs: [playlistId],
      );
      await _clearSelectionIfMatches(
        transaction,
        AppDatabase.selectedEditingPlaylistSetting,
        syncId,
      );
      await _clearSelectionIfMatches(
        transaction,
        AppDatabase.activePlaybackPlaylistSetting,
        syncId,
      );
    });
  }

  Future<String?> selectedForEditingSyncId() async {
    return (await _database).readSetting(
      AppDatabase.selectedEditingPlaylistSetting,
    );
  }

  Future<void> selectForEditing(String? syncId) async {
    await _setPlaylistSetting(
      AppDatabase.selectedEditingPlaylistSetting,
      syncId,
    );
  }

  Future<String?> activePlaybackSyncId() async {
    return (await _database).readSetting(
      AppDatabase.activePlaybackPlaylistSetting,
    );
  }

  Future<void> setActivePlaybackPlaylist(String? syncId) async {
    await _setPlaylistSetting(
      AppDatabase.activePlaybackPlaylistSetting,
      syncId,
    );
  }

  Future<List<int>> trackIds(String syncId) async {
    final db = await (await _database).database;
    final playlistId = await _requirePlaylistId(db, syncId);
    final rows = await db.query(
      'playlist_tracks',
      columns: ['track_id'],
      where: 'playlist_id = ?',
      whereArgs: [playlistId],
      orderBy: 'position',
    );
    return rows.map((row) => row['track_id']! as int).toList(growable: false);
  }

  Future<void> addTrack(String syncId, int trackId) async {
    final db = await (await _database).database;
    await db.transaction((transaction) async {
      final playlistId = await _requirePlaylistId(transaction, syncId);
      final existing = await transaction.query(
        'playlist_tracks',
        columns: ['track_id'],
        where: 'playlist_id = ? AND track_id = ?',
        whereArgs: [playlistId, trackId],
        limit: 1,
      );
      if (existing.isNotEmpty) {
        return;
      }

      final rows = await transaction.rawQuery(
        'SELECT COALESCE(MAX(position), -1) + 1 AS next_position '
        'FROM playlist_tracks WHERE playlist_id = ?',
        [playlistId],
      );
      await transaction.insert('playlist_tracks', {
        'playlist_id': playlistId,
        'track_id': trackId,
        'position': rows.single['next_position']! as int,
        'added_at': _now(),
      });
    });
  }

  Future<void> removeTrack(String syncId, int trackId) async {
    final db = await (await _database).database;
    await db.transaction((transaction) async {
      final playlistId = await _requirePlaylistId(transaction, syncId);
      await transaction.delete(
        'playlist_tracks',
        where: 'playlist_id = ? AND track_id = ?',
        whereArgs: [playlistId, trackId],
      );
      await _compactPositions(transaction, playlistId);
    });
  }

  Future<void> moveTrack(String syncId, int fromIndex, int toIndex) async {
    final db = await (await _database).database;
    await db.transaction((transaction) async {
      final playlistId = await _requirePlaylistId(transaction, syncId);
      final rows = (await transaction.query(
        'playlist_tracks',
        columns: ['track_id', 'added_at'],
        where: 'playlist_id = ?',
        whereArgs: [playlistId],
        orderBy: 'position',
      )).toList(growable: true);
      if (fromIndex < 0 ||
          fromIndex >= rows.length ||
          toIndex < 0 ||
          toIndex >= rows.length) {
        throw RangeError('Playlist track position is out of range.');
      }
      if (fromIndex == toIndex) {
        return;
      }

      final moved = rows.removeAt(fromIndex);
      rows.insert(toIndex, moved);
      await transaction.delete(
        'playlist_tracks',
        where: 'playlist_id = ?',
        whereArgs: [playlistId],
      );
      final batch = transaction.batch();
      for (var index = 0; index < rows.length; index++) {
        batch.insert('playlist_tracks', {
          'playlist_id': playlistId,
          'track_id': rows[index]['track_id'],
          'position': index,
          'added_at': rows[index]['added_at'],
        });
      }
      await batch.commit(noResult: true);
    });
  }

  Future<Playlist> _getBySyncId(String syncId) async {
    final db = await (await _database).database;
    final rows = await db.rawQuery(
      '''
      SELECT playlists.*,
             COUNT(playlist_tracks.track_id) AS track_count,
             COALESCE(SUM(tracks.duration_ms), 0) AS duration_ms
      FROM playlists
      LEFT JOIN playlist_tracks ON playlist_tracks.playlist_id = playlists.id
      LEFT JOIN tracks ON tracks.id = playlist_tracks.track_id
      WHERE playlists.sync_id = ? AND playlists.deleted_at IS NULL
      GROUP BY playlists.id
      ''',
      [syncId],
    );
    if (rows.isEmpty) {
      throw PlaylistNotFoundException(syncId);
    }
    return _fromRow(rows.single);
  }

  Future<void> _setPlaylistSetting(String key, String? syncId) async {
    final database = await _database;
    if (syncId == null) {
      await database.writeSetting(key, '');
      return;
    }
    await _getBySyncId(syncId);
    await database.writeSetting(key, syncId);
  }

  Future<void> _clearSelectionIfMatches(
    DatabaseExecutor transaction,
    String key,
    String syncId,
  ) async {
    final rows = await transaction.query(
      'app_settings',
      columns: ['value'],
      where: 'key = ?',
      whereArgs: [key],
      limit: 1,
    );
    if (rows.isNotEmpty && rows.single['value'] == syncId) {
      await transaction.delete(
        'app_settings',
        where: 'key = ?',
        whereArgs: [key],
      );
    }
  }

  Future<int> _requirePlaylistId(
    DatabaseExecutor database,
    String syncId,
  ) async {
    final rows = await database.query(
      'playlists',
      columns: ['id'],
      where: 'sync_id = ? AND deleted_at IS NULL',
      whereArgs: [syncId],
      limit: 1,
    );
    if (rows.isEmpty) {
      throw PlaylistNotFoundException(syncId);
    }
    return rows.single['id']! as int;
  }

  Future<void> _ensureUniqueName(
    DatabaseExecutor database,
    String normalizedName, {
    int? excludingId,
  }) async {
    final rows = await database.query(
      'playlists',
      columns: ['id'],
      where: excludingId == null
          ? 'normalized_name = ? AND deleted_at IS NULL'
          : 'normalized_name = ? AND id != ? AND deleted_at IS NULL',
      whereArgs: excludingId == null
          ? [normalizedName]
          : [normalizedName, excludingId],
      limit: 1,
    );
    if (rows.isNotEmpty) {
      throw PlaylistNameAlreadyExistsException(normalizedName);
    }
  }

  Future<void> _compactPositions(
    DatabaseExecutor transaction,
    int playlistId,
  ) async {
    final rows = await transaction.query(
      'playlist_tracks',
      columns: ['track_id', 'added_at'],
      where: 'playlist_id = ?',
      whereArgs: [playlistId],
      orderBy: 'position',
    );
    await transaction.delete(
      'playlist_tracks',
      where: 'playlist_id = ?',
      whereArgs: [playlistId],
    );
    final batch = transaction.batch();
    for (var index = 0; index < rows.length; index++) {
      batch.insert('playlist_tracks', {
        'playlist_id': playlistId,
        'track_id': rows[index]['track_id'],
        'position': index,
        'added_at': rows[index]['added_at'],
      });
    }
    await batch.commit(noResult: true);
  }

  static Playlist _fromRow(Map<String, Object?> row) {
    return Playlist(
      id: row['id']! as int,
      syncId: row['sync_id']! as String,
      name: row['name']! as String,
      description: row['description']! as String,
      trackCount: row['track_count']! as int,
      durationMs: row['duration_ms']! as int,
    );
  }

  static String _cleanName(String value) {
    final cleaned = value.trim().replaceAll(RegExp(r'\s+'), ' ');
    if (cleaned.isEmpty) {
      throw ArgumentError.value(
        value,
        'name',
        'Playlist name cannot be empty.',
      );
    }
    return cleaned;
  }

  static String _normalize(String value) => value.toLowerCase();

  static String _now() => DateTime.now().toUtc().toIso8601String();
}

class PlaylistNameAlreadyExistsException implements Exception {
  const PlaylistNameAlreadyExistsException(this.normalizedName);

  final String normalizedName;
}

class PlaylistNotFoundException implements Exception {
  const PlaylistNotFoundException(this.syncId);

  final String syncId;
}
