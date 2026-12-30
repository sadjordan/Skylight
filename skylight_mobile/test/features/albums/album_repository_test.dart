import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/albums/data/album_repository.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(sqfliteFfiInit);

  late Directory temporaryDirectory;
  late AppDatabase database;
  late AlbumRepository repository;

  setUp(() async {
    temporaryDirectory = await Directory.systemTemp.createTemp(
      'skylight-mobile-album-repo-',
    );
    database = AppDatabase(
      factory: databaseFactoryFfi,
      databasePath: '${temporaryDirectory.path}/test.db',
    );
    repository = AlbumRepository(
      Future.value(database),
      musicDirectory: Future.value(Directory('${temporaryDirectory.path}/music')),
    );
  });

  tearDown(() async {
    await database.close();
    await temporaryDirectory.delete(recursive: true);
  });

  test('lists albums and returns tracks in disc and track order', () async {
    final db = await database.database;
    final now = DateTime.now().toUtc().toIso8601String();
    final artistId = await db.insert('artists', {
      'sync_id': 'artist-1',
      'name': 'Maisie Peters',
      'normalized_name': 'maisie peters',
      'created_at': now,
      'updated_at': now,
    });
    final albumId = await db.insert('albums', {
      'sync_id': 'album-1',
      'title': 'The Good Witch',
      'normalized_title': 'the good witch',
      'artist_id': artistId,
      'release_year': 2023,
      'created_at': now,
      'updated_at': now,
    });
    await db.insert('tracks', {
      'sync_id': 't-3',
      'storage_key': 't3.mp3',
      'title': 'Disc 2 Track 1',
      'normalized_title': 'disc 2 track 1',
      'artist_id': artistId,
      'album_id': albumId,
      'disc_number': 2,
      'track_number': 1,
      'duration_ms': 180000,
      'imported_at': now,
      'created_at': now,
      'updated_at': now,
    });
    await db.insert('tracks', {
      'sync_id': 't-2',
      'storage_key': 't2.mp3',
      'title': 'Second Track',
      'normalized_title': 'second track',
      'artist_id': artistId,
      'album_id': albumId,
      'disc_number': 1,
      'track_number': 2,
      'duration_ms': 200000,
      'imported_at': now,
      'created_at': now,
      'updated_at': now,
    });
    await db.insert('tracks', {
      'sync_id': 't-1',
      'storage_key': 't1.mp3',
      'title': 'First Track',
      'normalized_title': 'first track',
      'artist_id': artistId,
      'album_id': albumId,
      'disc_number': 1,
      'track_number': 1,
      'duration_ms': 150000,
      'imported_at': now,
      'created_at': now,
      'updated_at': now,
    });

    final albums = await repository.getAlbums();
    expect(albums, hasLength(1));
    expect(albums.single.title, 'The Good Witch');
    expect(albums.single.artistName, 'Maisie Peters');
    expect(albums.single.trackCount, 3);
    expect(albums.single.durationMs, 530000);

    final tracks = await repository.getAlbumTracks(albumId);
    expect(
      tracks.map((t) => t.title).toList(),
      ['First Track', 'Second Track', 'Disc 2 Track 1'],
    );
  });
}
