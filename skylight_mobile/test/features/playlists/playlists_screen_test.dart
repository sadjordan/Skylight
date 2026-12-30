import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/playlists/data/playlist_repository.dart';
import 'package:skylight_mobile/features/playlists/domain/playlist.dart';
import 'package:skylight_mobile/features/playlists/presentation/playlists_screen.dart';

class _FakePlaylistRepository implements PlaylistRepository {
  final List<Playlist> _playlists = [];
  String? _selectedSyncId;
  int _nextId = 1;

  @override
  Future<List<Playlist>> getPlaylists() async => List.unmodifiable(_playlists);

  @override
  Future<Playlist> createPlaylist(
    String name, {
    String description = '',
  }) async {
    final playlist = Playlist(
      id: _nextId,
      syncId: 'sync-$_nextId',
      name: name.trim(),
      description: description.trim(),
      trackCount: 0,
      durationMs: 0,
    );
    _nextId++;
    _playlists.add(playlist);
    return playlist;
  }

  @override
  Future<void> selectForEditing(String? syncId) async {
    _selectedSyncId = syncId;
  }

  @override
  Future<String?> selectedForEditingSyncId() async => _selectedSyncId;

  @override
  Future<String?> activePlaybackSyncId() async => null;

  @override
  Future<void> setActivePlaybackPlaylist(String? syncId) async {}

  @override
  Future<void> updatePlaylist(
    String syncId, {
    required String name,
    required String description,
  }) async {
    final index = _playlists.indexWhere((p) => p.syncId == syncId);
    if (index == -1) throw PlaylistNotFoundException(syncId);
    final existing = _playlists[index];
    _playlists[index] = Playlist(
      id: existing.id,
      syncId: existing.syncId,
      name: name.trim(),
      description: description.trim(),
      trackCount: existing.trackCount,
      durationMs: existing.durationMs,
    );
  }

  @override
  Future<void> deletePlaylist(String syncId) async {
    _playlists.removeWhere((p) => p.syncId == syncId);
    if (_selectedSyncId == syncId) {
      _selectedSyncId = null;
    }
  }

  @override
  Future<List<int>> trackIds(String syncId) async => const [];

  @override
  Future<void> addTrack(String syncId, int trackId) async {}

  @override
  Future<void> removeTrack(String syncId, int trackId) async {}

  @override
  Future<void> moveTrack(String syncId, int fromIndex, int toIndex) async {}
}

void main() {
  testWidgets('creates and selects a playlist without a widget assertion', (
    tester,
  ) async {
    final repository = _FakePlaylistRepository();

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          playlistRepositoryProvider.overrideWithValue(repository),
          libraryTracksProvider.overrideWith((ref) async => const <MusicTrack>[]),
          playlistTracksProvider.overrideWith(
            (ref, syncId) async => const <MusicTrack>[],
          ),
        ],
        child: const MaterialApp(
          home: Scaffold(body: PlaylistsScreen()),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Create'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).first, 'Road Trip');
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();

    expect(find.text('Road Trip'), findsWidgets);
    expect(tester.takeException(), isNull);
  });
}
