import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/library/application/local_music_library.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(sqfliteFfiInit);

  late Directory temporaryDirectory;
  late AppDatabase database;
  late LocalMusicLibrary library;

  setUp(() async {
    temporaryDirectory = await Directory.systemTemp.createTemp(
      'skylight-mobile-library-',
    );
    database = AppDatabase(
      factory: databaseFactoryFfi,
      databasePath: '${temporaryDirectory.path}/test.db',
    );
    library = LocalMusicLibrary(
      database: database,
      musicDirectory: Directory('${temporaryDirectory.path}/music'),
    );
  });

  tearDown(() async {
    await database.close();
    await temporaryDirectory.delete(recursive: true);
  });

  test('imports a local file once with a stable ID and content hash', () async {
    final source = File('${temporaryDirectory.path}/Unmarked Track.mp3');
    await source.writeAsBytes([0, 1, 2, 3, 4, 5]);

    final firstImport = await library.importFiles([source]);
    final duplicateImport = await library.importFiles([source]);
    final tracks = await library.getTracks();

    expect(firstImport.imported, 1);
    expect(firstImport.metadataFallbacks, 1);
    expect(duplicateImport.duplicates, 1);
    expect(tracks, hasLength(1));
    expect(tracks.single.title, 'Unmarked Track');
    expect(tracks.single.syncId, isNotEmpty);
    expect(tracks.single.contentSha256, hasLength(64));
    expect(await File(tracks.single.localPath).exists(), isTrue);
    final storedRecord = (await (await database.database).query(
      'tracks',
      columns: ['storage_key'],
    )).single;
    expect(
      storedRecord['storage_key'],
      isNot(contains(temporaryDirectory.path)),
    );
  });
}
