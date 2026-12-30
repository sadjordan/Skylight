import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/settings/data/app_settings_repository.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(sqfliteFfiInit);

  late Directory temporaryDirectory;
  late AppDatabase database;

  setUp(() async {
    temporaryDirectory = await Directory.systemTemp.createTemp(
      'skylight-mobile-db-',
    );
    database = AppDatabase(
      factory: databaseFactoryFfi,
      databasePath: '${temporaryDirectory.path}/test.db',
    );
  });

  tearDown(() async {
    await database.close();
    await temporaryDirectory.delete(recursive: true);
  });

  test('creates the versioned schema with foreign keys enabled', () async {
    final db = await database.database;
    final tables = await db.rawQuery(
      "SELECT name FROM sqlite_master WHERE type = 'table'",
    );
    final tableNames = tables.map((row) => row['name']).toSet();

    expect(AppDatabase.schemaVersion, 2);
    expect(
      tableNames,
      containsAll({
        'artists',
        'albums',
        'tracks',
        'playlists',
        'playlist_tracks',
        'queue_entries',
        'app_settings',
        'listening_events',
        'track_lyrics',
      }),
    );
    expect(
      (await db.rawQuery('PRAGMA foreign_keys')).single['foreign_keys'],
      1,
    );
  });

  test('persists theme settings after reopening the database', () async {
    final repository = AppSettingsRepository(Future.value(database));

    expect(await repository.getThemeMode(), ThemeMode.system);
    await repository.setThemeMode(ThemeMode.dark);
    await database.close();

    database = AppDatabase(
      factory: databaseFactoryFfi,
      databasePath: '${temporaryDirectory.path}/test.db',
    );
    final reopenedRepository = AppSettingsRepository(Future.value(database));

    expect(await reopenedRepository.getThemeMode(), ThemeMode.dark);
  });

  test(
    'creates an installation setting once and deduplicates history events',
    () async {
      final deviceId = await database.getOrCreateSetting(
        'sync_device_id',
        () => 'device-1',
      );
      final existingDeviceId = await database.getOrCreateSetting(
        'sync_device_id',
        () => 'device-2',
      );
      const event = {
        'event_id': 'event-1',
        'track_sync_id': 'track-1',
        'title_snapshot': 'Track',
        'event_type': 'play_started',
        'occurred_at': '2026-01-01T00:00:00.000Z',
        'origin_device_id': 'device-1',
      };

      expect(deviceId, 'device-1');
      expect(existingDeviceId, 'device-1');
      expect(await database.insertListeningEvent(event), isTrue);
      expect(await database.insertListeningEvent(event), isFalse);
      expect(
        await (await database.database).query('listening_events'),
        hasLength(1),
      );
    },
  );

  test('deleting a playlist cascades to its track memberships', () async {
    final db = await database.database;
    const timestamp = '2026-01-01T00:00:00.000Z';
    final trackId = await db.insert('tracks', {
      'sync_id': 'track-sync-id',
      'storage_key': 'audio/track-1.mp3',
      'title': 'Track',
      'normalized_title': 'track',
      'imported_at': timestamp,
      'created_at': timestamp,
      'updated_at': timestamp,
    });
    final playlistId = await db.insert('playlists', {
      'sync_id': 'playlist-sync-id',
      'name': 'Favorites',
      'normalized_name': 'favorites',
      'created_at': timestamp,
      'updated_at': timestamp,
    });
    await db.insert('playlist_tracks', {
      'playlist_id': playlistId,
      'track_id': trackId,
      'position': 0,
      'added_at': timestamp,
    });

    await db.delete('playlists', where: 'id = ?', whereArgs: [playlistId]);

    expect(
      await db.query(
        'playlist_tracks',
        where: 'playlist_id = ?',
        whereArgs: [playlistId],
      ),
      isEmpty,
    );
    expect(
      await db.query('tracks', where: 'id = ?', whereArgs: [trackId]),
      hasLength(1),
    );
  });
}
