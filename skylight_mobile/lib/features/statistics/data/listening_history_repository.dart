import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/statistics/domain/listening_event.dart';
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
}
