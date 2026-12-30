import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/statistics/domain/listening_event.dart';
import 'package:skylight_mobile/features/statistics/domain/listening_stats.dart';
import 'package:uuid/uuid.dart';

class ListeningHistoryRepository {
  ListeningHistoryRepository(this._database);

  final Future<AppDatabase> _database;
  static const _uuid = Uuid();

  Future<void> recordTrackEvent(MusicTrack track, String eventType) async {
    final database = await _database;
    final deviceId = await database.getOrCreateSetting(
      'sync_device_id',
      _uuid.v4,
    );
    final event = ListeningEvent(
      eventId: _uuid.v4(),
      trackSyncId: track.syncId,
      trackId: track.id,
      titleSnapshot: track.title,
      artistSnapshot: track.artist,
      eventType: eventType,
      occurredAt: DateTime.now().toUtc().toIso8601String(),
      originDeviceId: deviceId,
    );
    await insertSyncedEvent(event);
  }

  Future<bool> insertSyncedEvent(ListeningEvent event) async {
    return (await _database).insertListeningEvent({
      'event_id': event.eventId,
      'track_sync_id': event.trackSyncId,
      'track_id': event.trackId,
      'title_snapshot': event.titleSnapshot,
      'artist_snapshot': event.artistSnapshot,
      'event_type': event.eventType,
      'occurred_at': event.occurredAt,
      'origin_device_id': event.originDeviceId,
    });
  }

  Future<ListeningSummary> getSummary() async {
    final db = await (await _database).database;
    final rows = await db.rawQuery('''
      SELECT
        SUM(CASE WHEN event_type IN ('play_started', 'track_completed') THEN 1 ELSE 0 END) AS total_plays,
        SUM(CASE WHEN event_type = 'track_completed' THEN 1 ELSE 0 END) AS completed_plays,
        SUM(CASE WHEN event_type IN ('skip_next', 'skip_previous') THEN 1 ELSE 0 END) AS total_skips,
        COUNT(DISTINCT CASE WHEN event_type IN ('play_started', 'track_completed') THEN track_sync_id END) AS unique_tracks
      FROM listening_events
    ''');
    final row = rows.single;
    return ListeningSummary(
      totalPlays: (row['total_plays'] as int?) ?? 0,
      completedPlays: (row['completed_plays'] as int?) ?? 0,
      totalSkips: (row['total_skips'] as int?) ?? 0,
      uniqueTracks: (row['unique_tracks'] as int?) ?? 0,
    );
  }

  Future<List<ListeningEvent>> getRecentEvents({int limit = 50}) async {
    final db = await (await _database).database;
    final rows = await db.query(
      'listening_events',
      orderBy: 'occurred_at DESC',
      limit: limit,
    );
    return rows
        .map(
          (row) => ListeningEvent(
            eventId: row['event_id']! as String,
            trackSyncId: row['track_sync_id']! as String,
            trackId: row['track_id'] as int?,
            titleSnapshot: row['title_snapshot']! as String,
            artistSnapshot: row['artist_snapshot'] as String?,
            eventType: row['event_type']! as String,
            occurredAt: row['occurred_at']! as String,
            originDeviceId: row['origin_device_id'] as String?,
          ),
        )
        .toList(growable: false);
  }

  Future<List<TrackStat>> getTopPlayedTracks({int limit = 10}) {
    return _getTrackStats(
      eventTypes: const ['play_started', 'track_completed'],
      limit: limit,
    );
  }

  Future<List<TrackStat>> getMostSkippedTracks({int limit = 10}) {
    return _getTrackStats(
      eventTypes: const ['skip_next', 'skip_previous'],
      limit: limit,
    );
  }

  Future<List<TrackStat>> _getTrackStats({
    required List<String> eventTypes,
    required int limit,
  }) async {
    final db = await (await _database).database;
    final placeholders = List.filled(eventTypes.length, '?').join(', ');
    final rows = await db.rawQuery(
      '''
      SELECT track_sync_id,
             MAX(title_snapshot) AS title_snapshot,
             MAX(artist_snapshot) AS artist_snapshot,
             COUNT(*) AS event_count
      FROM listening_events
      WHERE event_type IN ($placeholders)
      GROUP BY track_sync_id
      ORDER BY event_count DESC, title_snapshot ASC
      LIMIT ?
      ''',
      [...eventTypes, limit],
    );
    return rows
        .map(
          (row) => TrackStat(
            trackSyncId: row['track_sync_id']! as String,
            title: row['title_snapshot']! as String,
            artist: row['artist_snapshot'] as String?,
            count: row['event_count']! as int,
          ),
        )
        .toList(growable: false);
  }
}
