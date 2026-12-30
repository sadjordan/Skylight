import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/lyrics/data/lyrics_repository.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(sqfliteFfiInit);

  late Directory temporaryDirectory;
  late AppDatabase database;
  late LyricsRepository repository;

  setUp(() async {
    temporaryDirectory = await Directory.systemTemp.createTemp(
      'skylight-mobile-lyrics-repo-',
    );
    database = AppDatabase(
      factory: databaseFactoryFfi,
      databasePath: '${temporaryDirectory.path}/test.db',
    );
    repository = LyricsRepository(Future.value(database));
  });

  tearDown(() async {
    await database.close();
    await temporaryDirectory.delete(recursive: true);
  });

  test('caches lyrics, reports status counts, and clears failed entries', () async {
    final db = await database.database;
    final now = DateTime.now().toUtc().toIso8601String();
    final t1 = await db.insert('tracks', {
      'sync_id': 't1',
      'storage_key': 't1.mp3',
      'title': 'Found Track',
      'normalized_title': 'found track',
      'imported_at': now,
      'created_at': now,
      'updated_at': now,
    });
    final t2 = await db.insert('tracks', {
      'sync_id': 't2',
      'storage_key': 't2.mp3',
      'title': 'Missing Lyrics Track',
      'normalized_title': 'missing lyrics track',
      'imported_at': now,
      'created_at': now,
      'updated_at': now,
    });
    await db.insert('tracks', {
      'sync_id': 't3',
      'storage_key': 't3.mp3',
      'title': 'Pending Track',
      'normalized_title': 'pending track',
      'imported_at': now,
      'created_at': now,
      'updated_at': now,
    });

    await repository.save(
      trackId: t1,
      status: 'found',
      plainLyrics: 'Some cached lyrics',
      source: 'lrclib',
    );
    await repository.save(trackId: t2, status: 'error');

    final loaded = await repository.getForTrack(t1);
    expect(loaded?.hasLyrics, isTrue);
    expect(loaded?.plainLyrics, 'Some cached lyrics');

    final counts = await repository.getStatusCounts();
    expect(counts.cached, 1);
    expect(counts.failed, 1);
    expect(counts.pending, 1);

    final cleared = await repository.clearFailed();
    expect(cleared, 1);

    final afterClear = await repository.getStatusCounts();
    expect(afterClear.cached, 1);
    expect(afterClear.failed, 0);
    expect(afterClear.pending, 2);
  });
}
