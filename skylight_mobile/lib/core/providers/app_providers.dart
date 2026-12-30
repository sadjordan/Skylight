import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/albums/data/album_repository.dart';
import 'package:skylight_mobile/features/albums/domain/album.dart';
import 'package:skylight_mobile/features/library/application/local_music_library.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/lyrics/application/lyrics_lookup_service.dart';
import 'package:skylight_mobile/features/lyrics/data/lyrics_repository.dart';
import 'package:skylight_mobile/features/lyrics/domain/track_lyrics.dart';
import 'package:skylight_mobile/features/playlists/data/playlist_repository.dart';
import 'package:skylight_mobile/features/playlists/domain/playlist.dart';
import 'package:skylight_mobile/features/queue/data/queue_repository.dart';
import 'package:skylight_mobile/features/settings/data/app_settings_repository.dart';
import 'package:skylight_mobile/features/statistics/data/listening_history_repository.dart';
import 'package:skylight_mobile/features/statistics/domain/listening_event.dart';
import 'package:skylight_mobile/features/statistics/domain/listening_stats.dart';

final appDatabaseProvider = FutureProvider<AppDatabase>((ref) async {
  final database = await AppDatabase.openDefault();
  ref.onDispose(database.close);
  return database;
});

final appSettingsRepositoryProvider = Provider<AppSettingsRepository>((ref) {
  return AppSettingsRepository(ref.watch(appDatabaseProvider.future));
});

final musicDirectoryProvider = FutureProvider<Directory>((ref) async {
  final documentsDirectory = await getApplicationDocumentsDirectory();
  final musicDirectory = Directory(path.join(documentsDirectory.path, 'music'));
  await musicDirectory.create(recursive: true);
  return musicDirectory;
});

final localMusicLibraryProvider = FutureProvider<LocalMusicLibrary>((
  ref,
) async {
  final musicDirectory = await ref.watch(musicDirectoryProvider.future);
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

final listeningSummaryProvider = FutureProvider<ListeningSummary>((ref) {
  return ref.watch(listeningHistoryRepositoryProvider).getSummary();
});

final recentListeningEventsProvider = FutureProvider<List<ListeningEvent>>((
  ref,
) {
  return ref.watch(listeningHistoryRepositoryProvider).getRecentEvents();
});

final topPlayedTracksProvider = FutureProvider<List<TrackStat>>((ref) {
  return ref.watch(listeningHistoryRepositoryProvider).getTopPlayedTracks();
});

final mostSkippedTracksProvider = FutureProvider<List<TrackStat>>((ref) {
  return ref.watch(listeningHistoryRepositoryProvider).getMostSkippedTracks();
});

final albumRepositoryProvider = Provider<AlbumRepository>((ref) {
  return AlbumRepository(
    ref.watch(appDatabaseProvider.future),
    musicDirectory: ref.watch(musicDirectoryProvider.future),
  );
});

final albumsProvider = FutureProvider<List<Album>>((ref) {
  return ref.watch(albumRepositoryProvider).getAlbums();
});

final albumTracksProvider = FutureProvider.family<List<MusicTrack>, int>((
  ref,
  albumId,
) {
  return ref.watch(albumRepositoryProvider).getAlbumTracks(albumId);
});

final lyricsRepositoryProvider = Provider<LyricsRepository>((ref) {
  return LyricsRepository(ref.watch(appDatabaseProvider.future));
});

final lyricsLookupServiceProvider = Provider<LyricsLookupService>((ref) {
  return LyricsLookupService();
});

final trackLyricsProvider = FutureProvider.family<TrackLyrics?, int>((
  ref,
  trackId,
) {
  return ref.watch(lyricsRepositoryProvider).getForTrack(trackId);
});

final lyricsStatusCountsProvider = FutureProvider<LyricsStatusCounts>((ref) {
  return ref.watch(lyricsRepositoryProvider).getStatusCounts();
});

final playlistRepositoryProvider = Provider<PlaylistRepository>((ref) {
  return PlaylistRepository(ref.watch(appDatabaseProvider.future));
});

final playlistsProvider = FutureProvider<List<Playlist>>((ref) {
  return ref.watch(playlistRepositoryProvider).getPlaylists();
});

final selectedEditingPlaylistIdProvider = FutureProvider<String?>((ref) {
  return ref.watch(playlistRepositoryProvider).selectedForEditingSyncId();
});

final activePlaybackPlaylistIdProvider = FutureProvider<String?>((ref) {
  return ref.watch(playlistRepositoryProvider).activePlaybackSyncId();
});

final playlistTracksProvider = FutureProvider.family<List<MusicTrack>, String>((
  ref,
  syncId,
) async {
  final repository = ref.watch(playlistRepositoryProvider);
  final ids = await repository.trackIds(syncId);
  return (await ref.watch(localMusicLibraryProvider.future))
      .getTracksByIds(ids);
});

final queueRepositoryProvider = Provider<QueueRepository>((ref) {
  return QueueRepository(ref.watch(appDatabaseProvider.future));
});
