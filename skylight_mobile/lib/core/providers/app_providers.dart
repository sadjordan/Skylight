import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/library/application/local_music_library.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/settings/data/app_settings_repository.dart';
import 'package:skylight_mobile/features/statistics/data/listening_history_repository.dart';

final appDatabaseProvider = FutureProvider<AppDatabase>((ref) async {
  final database = await AppDatabase.openDefault();
  ref.onDispose(database.close);
  return database;
});

final appSettingsRepositoryProvider = Provider<AppSettingsRepository>((ref) {
  return AppSettingsRepository(ref.watch(appDatabaseProvider.future));
});

final localMusicLibraryProvider = FutureProvider<LocalMusicLibrary>((
  ref,
) async {
  final documentsDirectory = await getApplicationDocumentsDirectory();
  final musicDirectory = Directory(path.join(documentsDirectory.path, 'music'));
  await musicDirectory.create(recursive: true);
  return LocalMusicLibrary(
    database: await ref.watch(appDatabaseProvider.future),
    musicDirectory: musicDirectory,
  );
});

final libraryTracksProvider = FutureProvider<List<MusicTrack>>((ref) async {
  return (await ref.watch(localMusicLibraryProvider.future)).getTracks();
});

final listeningHistoryRepositoryProvider = Provider<ListeningHistoryRepository>(
  (ref) {
    return ListeningHistoryRepository(ref.watch(appDatabaseProvider.future));
  },
);
