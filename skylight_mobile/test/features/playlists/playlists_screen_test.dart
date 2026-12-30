import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/library/application/local_music_library.dart';
import 'package:skylight_mobile/features/playlists/presentation/playlists_screen.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(sqfliteFfiInit);

  late Directory temporaryDirectory;
  late AppDatabase database;

  setUp(() async {
    temporaryDirectory = await Directory.systemTemp.createTemp(
      'skylight-mobile-playlist-screen-',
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

  testWidgets('creates and selects a playlist without a widget assertion', (
    tester,
  ) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          appDatabaseProvider.overrideWith((ref) async => database),
          localMusicLibraryProvider.overrideWith(
            (ref) async => LocalMusicLibrary(
              database: database,
              musicDirectory: Directory(
                '${temporaryDirectory.path}/music',
              ),
            ),
          ),
        ],
        child: const MaterialApp(
          home: Scaffold(body: PlaylistsScreen()),
        ),
      ),
    );
    await tester.pump(const Duration(seconds: 1));

    await tester.tap(find.text('Create'));
    await tester.pump(const Duration(milliseconds: 400));
    await tester.enterText(find.byType(TextField).first, 'Road Trip');
    await tester.tap(find.text('Save'));
    await tester.pump(const Duration(seconds: 1));

    // ignore: avoid_print
    print(await (await database.database).query('playlists'));
    // ignore: avoid_print
    print(
      tester.widgetList<Text>(find.byType(Text)).map((text) => text.data).toList(),
    );
    expect(find.text('Road Trip'), findsWidgets);
    expect(tester.takeException(), isNull);
  });
}
