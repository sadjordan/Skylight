import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/queue/data/queue_repository.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(sqfliteFfiInit);

  late Directory temporaryDirectory;
  late AppDatabase database;
  late QueueRepository queue;

  setUp(() async {
    temporaryDirectory = await Directory.systemTemp.createTemp(
      'skylight-mobile-queue-',
    );
    database = AppDatabase(
      factory: databaseFactoryFfi,
      databasePath: '${temporaryDirectory.path}/test.db',
    );
    queue = QueueRepository(Future.value(database));
    final db = await database.database;
    const timestamp = '2026-01-01T00:00:00.000Z';
    for (var index = 1; index <= 3; index++) {
      await db.insert('tracks', {
        'sync_id': 'track-$index',
        'storage_key': 'track-$index.mp3',
        'title': 'Track $index',
        'normalized_title': 'track $index',
        'imported_at': timestamp,
        'created_at': timestamp,
        'updated_at': timestamp,
      });
    }
  });

  tearDown(() async {
    await database.close();
    await temporaryDirectory.delete(recursive: true);
  });

  test(
    'persists queue order and playback state across database reopen',
    () async {
      await queue.save(
        trackIds: [3, 1, 2],
        currentIndex: 1,
        positionMs: 12500,
        repeatMode: 'all',
        shuffleEnabled: true,
        activePlaylistSyncId: 'playlist-1',
      );
      await database.close();

      database = AppDatabase(
        factory: databaseFactoryFfi,
        databasePath: '${temporaryDirectory.path}/test.db',
      );
      queue = QueueRepository(Future.value(database));
      final restored = await queue.load();

      expect(restored.trackIds, [3, 1, 2]);
      expect(restored.currentIndex, 1);
      expect(restored.positionMs, 12500);
      expect(restored.repeatMode, 'all');
      expect(restored.shuffleEnabled, isTrue);
      expect(restored.activePlaylistSyncId, 'playlist-1');
    },
  );

  test('clearing queue resets items and active playback state', () async {
    await queue.save(
      trackIds: [1, 2],
      currentIndex: 1,
      positionMs: 8000,
      repeatMode: 'one',
      shuffleEnabled: true,
      activePlaylistSyncId: 'playlist-1',
    );

    await queue.save(
      trackIds: const [],
      currentIndex: null,
      positionMs: 0,
      repeatMode: 'none',
      shuffleEnabled: false,
    );
    final restored = await queue.load();

    expect(restored.trackIds, isEmpty);
    expect(restored.currentIndex, isNull);
    expect(restored.positionMs, 0);
    expect(restored.repeatMode, 'none');
    expect(restored.shuffleEnabled, isFalse);
    expect(restored.activePlaylistSyncId, isNull);
  });
}
