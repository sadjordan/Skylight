import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/statistics/data/listening_history_repository.dart';
import 'package:skylight_mobile/features/statistics/domain/listening_event.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(sqfliteFfiInit);

  late Directory temporaryDirectory;
  late AppDatabase database;
  late ListeningHistoryRepository repository;

  setUp(() async {
    temporaryDirectory = await Directory.systemTemp.createTemp(
      'skylight-mobile-stats-repo-',
    );
    database = AppDatabase(
      factory: databaseFactoryFfi,
      databasePath: '${temporaryDirectory.path}/test.db',
    );
    repository = ListeningHistoryRepository(Future.value(database));
  });

  tearDown(() async {
    await database.close();
    await temporaryDirectory.delete(recursive: true);
  });

  test('aggregates summary, history, top played, and most skipped', () async {
    final events = [
      const ListeningEvent(
        eventId: 'e1',
        trackSyncId: 'song-a',
        titleSnapshot: 'Song A',
        artistSnapshot: 'Artist 1',
        eventType: 'play_started',
        occurredAt: '2026-12-30T10:00:00Z',
      ),
      const ListeningEvent(
        eventId: 'e2',
        trackSyncId: 'song-a',
        titleSnapshot: 'Song A',
        artistSnapshot: 'Artist 1',
        eventType: 'track_completed',
        occurredAt: '2026-12-30T10:03:00Z',
      ),
      const ListeningEvent(
        eventId: 'e3',
        trackSyncId: 'song-b',
        titleSnapshot: 'Song B',
        artistSnapshot: 'Artist 2',
        eventType: 'play_started',
        occurredAt: '2026-12-30T10:04:00Z',
      ),
      const ListeningEvent(
        eventId: 'e4',
        trackSyncId: 'song-b',
        titleSnapshot: 'Song B',
        artistSnapshot: 'Artist 2',
        eventType: 'skip_next',
        occurredAt: '2026-12-30T10:04:30Z',
      ),
    ];

    for (final event in events) {
      await repository.insertSyncedEvent(event);
    }

    final summary = await repository.getSummary();
    expect(summary.totalPlays, 3);
    expect(summary.completedPlays, 1);
    expect(summary.totalSkips, 1);
    expect(summary.uniqueTracks, 2);

    final recent = await repository.getRecentEvents(limit: 2);
    expect(recent.map((e) => e.eventId).toList(), ['e4', 'e3']);

    final topPlayed = await repository.getTopPlayedTracks();
    expect(topPlayed.first.title, 'Song A');
    expect(topPlayed.first.count, 2);

    final mostSkipped = await repository.getMostSkippedTracks();
    expect(mostSkipped.single.title, 'Song B');
    expect(mostSkipped.single.count, 1);
  });
}
