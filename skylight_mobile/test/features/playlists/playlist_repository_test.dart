import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/playlists/data/playlist_repository.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(sqfliteFfiInit);

  late Directory temporaryDirectory;
  late AppDatabase database;
  late PlaylistRepository playlists;

  setUp(() async {
    temporaryDirectory = await Directory.systemTemp.createTemp(
      'skylight-mobile-playlists-',
    );
    database = AppDatabase(
      factory: databaseFactoryFfi,
      databasePath: '${temporaryDirectory.path}/test.db',
    );
    playlists = PlaylistRepository(Future.value(database));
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

  test('validates names and prevents case-insensitive duplicates', () async {
    final playlist = await playlists.createPlaylist('  Road Trip  ');

    expect(playlist.name, 'Road Trip');
    await expectLater(
      playlists.createPlaylist('road   trip'),
      throwsA(isA<PlaylistNameAlreadyExistsException>()),
    );
    await expectLater(playlists.createPlaylist('   '), throwsArgumentError);
  });

  test(
    'keeps editing selection distinct from active playback playlist',
    () async {
      final editing = await playlists.createPlaylist('Editing');
      final playing = await playlists.createPlaylist('Playing');

      await playlists.selectForEditing(editing.syncId);
      await playlists.setActivePlaybackPlaylist(playing.syncId);

      expect(await playlists.selectedForEditingSyncId(), editing.syncId);
      expect(await playlists.activePlaybackSyncId(), playing.syncId);
    },
  );

  test('adds tracks once and supports removal and reordering', () async {
    final playlist = await playlists.createPlaylist('Favorites');

    await playlists.addTrack(playlist.syncId, 1);
    await playlists.addTrack(playlist.syncId, 2);
    await playlists.addTrack(playlist.syncId, 3);
    await playlists.addTrack(playlist.syncId, 2);
    await playlists.moveTrack(playlist.syncId, 0, 2);

    expect(await playlists.trackIds(playlist.syncId), [2, 3, 1]);
    await playlists.removeTrack(playlist.syncId, 3);
    expect(await playlists.trackIds(playlist.syncId), [2, 1]);

    final tracks = await (await database.database).query('tracks');
    expect(tracks, hasLength(3));
  });

  test('deletes playlist memberships without deleting audio records', () async {
    final playlist = await playlists.createPlaylist('Temporary');
    await playlists.addTrack(playlist.syncId, 1);
    await playlists.selectForEditing(playlist.syncId);
    await playlists.setActivePlaybackPlaylist(playlist.syncId);

    await playlists.deletePlaylist(playlist.syncId);

    expect(await playlists.getPlaylists(), isEmpty);
    expect(await playlists.selectedForEditingSyncId(), isNull);
    expect(await playlists.activePlaybackSyncId(), isNull);
    expect(await (await database.database).query('tracks'), hasLength(3));
  });
}
