import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/lyrics/domain/track_lyrics.dart';
import 'package:sqflite/sqflite.dart';

class LyricsRepository {
  const LyricsRepository(this._database);

  final Future<AppDatabase> _database;

  Future<TrackLyrics?> getForTrack(int trackId) async {
    final db = await (await _database).database;
    final rows = await db.query(
      'track_lyrics',
      where: 'track_id = ?',
      whereArgs: [trackId],
      limit: 1,
    );
    if (rows.isEmpty) return null;
    final row = rows.single;
    return TrackLyrics(
      trackId: row['track_id']! as int,
      plainLyrics: row['plain_lyrics'] as String?,
      source: row['source'] as String?,
      status: row['status']! as String,
      fetchedAt: row['fetched_at']! as String,
    );
  }

  Future<TrackLyrics> save({
    required int trackId,
    required String status,
    String? plainLyrics,
    String? source,
  }) async {
    final fetchedAt = DateTime.now().toUtc().toIso8601String();
    final db = await (await _database).database;
    await db.insert('track_lyrics', {
      'track_id': trackId,
      'plain_lyrics': plainLyrics,
      'source': source,
      'status': status,
      'fetched_at': fetchedAt,
    }, conflictAlgorithm: ConflictAlgorithm.replace);
    return TrackLyrics(
      trackId: trackId,
      plainLyrics: plainLyrics,
      source: source,
      status: status,
      fetchedAt: fetchedAt,
    );
  }

  Future<void> clear(int trackId) async {
    final db = await (await _database).database;
    await db.delete(
      'track_lyrics',
      where: 'track_id = ?',
      whereArgs: [trackId],
    );
  }

  Future<int> clearFailed() async {
    final db = await (await _database).database;
    return db.delete(
      'track_lyrics',
      where: 'status IN (?, ?)',
      whereArgs: const ['not_found', 'error'],
    );
  }

  Future<LyricsStatusCounts> getStatusCounts() async {
    final db = await (await _database).database;
    final rows = await db.rawQuery('''
      SELECT
        SUM(CASE WHEN track_lyrics.status = 'found' THEN 1 ELSE 0 END) AS cached,
        SUM(CASE WHEN track_lyrics.status IN ('not_found', 'error') THEN 1 ELSE 0 END) AS failed,
        SUM(CASE WHEN track_lyrics.track_id IS NULL THEN 1 ELSE 0 END) AS pending
      FROM tracks
      LEFT JOIN track_lyrics ON track_lyrics.track_id = tracks.id
      WHERE tracks.deleted_at IS NULL
    ''');
    final row = rows.single;
    return LyricsStatusCounts(
      cached: (row['cached'] as int?) ?? 0,
      pending: (row['pending'] as int?) ?? 0,
      failed: (row['failed'] as int?) ?? 0,
    );
  }
}
