import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:just_audio/just_audio.dart';
import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/albums/presentation/albums_view.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/player/application/audio_handler_provider.dart';
import 'package:skylight_mobile/features/playlists/data/playlist_repository.dart';
import 'package:skylight_mobile/features/playlists/domain/playlist.dart';
import 'package:skylight_mobile/features/playlists/presentation/widgets/add_tracks_sheet.dart';
import 'package:skylight_mobile/features/playlists/presentation/widgets/playlist_editor_dialog.dart';
import 'package:skylight_mobile/features/playlists/presentation/widgets/selected_playlist_details.dart';
import 'package:skylight_mobile/shared/utils/snackbar.dart';
import 'package:skylight_mobile/shared/widgets/feature_not_ready_state.dart';
import 'package:sqflite/sqflite.dart';

class PlaylistsScreen extends ConsumerStatefulWidget {
  const PlaylistsScreen({super.key});

  @override
  ConsumerState<PlaylistsScreen> createState() => _PlaylistsScreenState();
}

enum _LibraryCollectionTab { playlists, albums }

class _PlaylistsScreenState extends ConsumerState<PlaylistsScreen> {
  _LibraryCollectionTab _activeTab = _LibraryCollectionTab.playlists;

  @override
  Widget build(BuildContext context) {
    final selectedSyncId = ref
        .watch(selectedEditingPlaylistIdProvider)
        .asData
        ?.value;
    final activeSyncId = ref
        .watch(activePlaybackPlaylistIdProvider)
        .asData
        ?.value;
    final playlists = ref.watch(playlistsProvider);

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 12, 12, 8),
          child: Row(
            children: [
              Expanded(
                child: SegmentedButton<_LibraryCollectionTab>(
                  segments: const [
                    ButtonSegment(
                      value: _LibraryCollectionTab.playlists,
                      label: Text('Playlists'),
                    ),
                    ButtonSegment(
                      value: _LibraryCollectionTab.albums,
                      label: Text('Albums'),
                    ),
                  ],
                  selected: {_activeTab},
                  onSelectionChanged: (selection) {
                    if (selection.isNotEmpty) {
                      setState(() => _activeTab = selection.single);
                    }
                  },
                ),
              ),
              if (_activeTab == _LibraryCollectionTab.playlists) ...[
                const SizedBox(width: 8),
                FilledButton.icon(
                  onPressed: _createPlaylist,
                  icon: const Icon(Icons.add),
                  label: const Text('Create'),
                ),
              ],
            ],
          ),
        ),
        if (_activeTab == _LibraryCollectionTab.albums)
          const Expanded(child: AlbumsView())
        else
          Expanded(
            child: playlists.when(
              data: (items) {
                final selected = _findPlaylist(items, selectedSyncId);
                return ListView(
                  padding: const EdgeInsets.fromLTRB(12, 4, 12, 20),
                  children: [
                    if (items.isEmpty)
                      const FeatureNotReadyState(
                        icon: Icons.playlist_add,
                        title: 'No playlists yet',
                        description:
                            'Create a playlist to organize your music.',
                      )
                    else
                      for (final playlist in items)
                        Card(
                          child: ListTile(
                            selected: playlist.syncId == selectedSyncId,
                            leading: const Icon(Icons.queue_music),
                            title: Text(playlist.name),
                            subtitle: Text(
                              '${playlist.trackCount} tracks'
                              '${playlist.syncId == selectedSyncId ? ' · Selected for editing' : ''}'
                              '${playlist.syncId == activeSyncId ? ' · Active playback' : ''}',
                            ),
                            trailing: PopupMenuButton<String>(
                              tooltip: 'Actions for ${playlist.name}',
                              onSelected: (action) {
                                if (action == 'edit') {
                                  unawaited(_editPlaylist(playlist));
                                } else if (action == 'delete') {
                                  unawaited(_deletePlaylist(playlist));
                                }
                              },
                              itemBuilder: (context) => const [
                                PopupMenuItem(
                                  value: 'edit',
                                  child: Text('Edit playlist'),
                                ),
                                PopupMenuItem(
                                  value: 'delete',
                                  child: Text('Delete playlist'),
                                ),
                              ],
                            ),
                            onTap: () =>
                                unawaited(_selectForEditing(playlist.syncId)),
                          ),
                        ),
                    if (selected != null)
                      SelectedPlaylistDetails(
                        playlist: selected,
                        isActive: selected.syncId == activeSyncId,
                        onPlay: () => _playPlaylist(selected),
                        onAddTracks: () => _showAddTracks(selected),
                        onEdit: () => _editPlaylist(selected),
                        onDelete: () => _deletePlaylist(selected),
                        onRemoveTrack: (track) => _removeTrack(selected, track),
                      ),
                  ],
                );
              },
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (_, _) => Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Text('Playlists could not be loaded.'),
                    const SizedBox(height: 12),
                    OutlinedButton(
                      onPressed: () => ref.invalidate(playlistsProvider),
                      child: const Text('Try again'),
                    ),
                  ],
                ),
              ),
            ),
          ),
      ],
    );
  }

  Future<void> _createPlaylist() async {
    final details = await _editDialog();
    if (details == null || !mounted) return;
    try {
      final playlist = await ref
          .read(playlistRepositoryProvider)
          .createPlaylist(details.name, description: details.description);
      await ref
          .read(playlistRepositoryProvider)
          .selectForEditing(playlist.syncId);
      _invalidatePlaylistLists(playlist.syncId);
    } on PlaylistNameAlreadyExistsException {
      _showMessage('A playlist with that name already exists.');
    } on ArgumentError catch (error) {
      _showMessage(error.message?.toString() ?? 'Enter a playlist name.');
    } on DatabaseException {
      _showMessage('The playlist could not be saved.');
    }
  }

  Future<void> _selectForEditing(String syncId) async {
    try {
      await ref.read(playlistRepositoryProvider).selectForEditing(syncId);
      ref.invalidate(selectedEditingPlaylistIdProvider);
    } on DatabaseException {
      _showMessage('The selected playlist could not be saved.');
    }
  }

  Future<void> _editPlaylist(Playlist playlist) async {
    final details = await _editDialog(playlist: playlist);
    if (details == null || !mounted) return;
    try {
      await ref
          .read(playlistRepositoryProvider)
          .updatePlaylist(
            playlist.syncId,
            name: details.name,
            description: details.description,
          );
      _invalidatePlaylistLists(playlist.syncId);
    } on PlaylistNameAlreadyExistsException {
      _showMessage('A playlist with that name already exists.');
    } on PlaylistNotFoundException {
      _showMessage('That playlist no longer exists.');
      ref.invalidate(playlistsProvider);
    } on ArgumentError catch (error) {
      _showMessage(error.message?.toString() ?? 'Enter a playlist name.');
    } on DatabaseException {
      _showMessage('The playlist could not be updated.');
    }
  }

  Future<PlaylistDetails?> _editDialog({Playlist? playlist}) {
    return showDialog<PlaylistDetails>(
      context: context,
      builder: (context) => PlaylistEditorDialog(playlist: playlist),
    );
  }

  Future<void> _deletePlaylist(Playlist playlist) async {
    final shouldDelete = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete playlist?'),
        content: Text(
          '"${playlist.name}" will be deleted. Its audio files will stay in your library.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (shouldDelete != true || !mounted) return;
    try {
      await ref
          .read(playlistRepositoryProvider)
          .deletePlaylist(playlist.syncId);
      _invalidatePlaylistLists(playlist.syncId);
      ref.invalidate(activePlaybackPlaylistIdProvider);
    } on PlaylistNotFoundException {
      _showMessage('That playlist no longer exists.');
      ref.invalidate(playlistsProvider);
    } on DatabaseException {
      _showMessage('The playlist could not be deleted.');
    }
  }

  Future<void> _showAddTracks(Playlist playlist) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (context) => FractionallySizedBox(
        heightFactor: 0.8,
        child: AddTracksSheet(
          playlist: playlist,
          onAdd: (track) => _addTrack(playlist, track),
        ),
      ),
    );
  }

  Future<void> _addTrack(Playlist playlist, MusicTrack track) async {
    try {
      await ref
          .read(playlistRepositoryProvider)
          .addTrack(playlist.syncId, track.id);
      ref.invalidate(playlistTracksProvider(playlist.syncId));
      ref.invalidate(playlistsProvider);
    } on PlaylistNotFoundException {
      _showMessage('That playlist no longer exists.');
      ref.invalidate(playlistsProvider);
    } on DatabaseException {
      _showMessage('The track could not be added to the playlist.');
    }
  }

  Future<void> _removeTrack(Playlist playlist, MusicTrack track) async {
    try {
      await ref
          .read(playlistRepositoryProvider)
          .removeTrack(playlist.syncId, track.id);
      ref.invalidate(playlistTracksProvider(playlist.syncId));
      ref.invalidate(playlistsProvider);
    } on PlaylistNotFoundException {
      _showMessage('That playlist no longer exists.');
      ref.invalidate(playlistsProvider);
    } on DatabaseException {
      _showMessage('The track could not be removed from the playlist.');
    }
  }

  Future<void> _playPlaylist(Playlist playlist) async {
    try {
      final tracks = await ref.read(
        playlistTracksProvider(playlist.syncId).future,
      );
      final playableTracks = tracks
          .where((track) => track.isAvailable)
          .toList(growable: false);
      if (playableTracks.isEmpty) {
        _showMessage(
          tracks.isEmpty
              ? 'Add tracks to this playlist before playing it.'
              : 'No playlist tracks are currently available.',
        );
        return;
      }
      final handler = await ref.read(audioHandlerProvider.future);
      await handler.customAction('playPlaylist', {
        'playlistSyncId': playlist.syncId,
        'tracks': playableTracks.map((t) => t.toPayload()).toList(growable: false),
      });
      ref.invalidate(activePlaybackPlaylistIdProvider);
    } on PlatformException {
      _showMessage('Playback could not start. Check the audio files.');
    } on PlayerException catch (error) {
      _showMessage(error.message ?? 'Playback could not start.');
    } on DatabaseException {
      _showMessage('The playback queue could not be saved.');
    }
  }

  void _invalidatePlaylistLists(String syncId) {
    ref.invalidate(playlistsProvider);
    ref.invalidate(selectedEditingPlaylistIdProvider);
    ref.invalidate(playlistTracksProvider(syncId));
  }

  void _showMessage(String message) {
    if (!mounted) return;
    showAppSnackBar(context, message);
  }

  static Playlist? _findPlaylist(List<Playlist> items, String? syncId) {
    if (syncId == null) return null;
    for (final playlist in items) {
      if (playlist.syncId == syncId) return playlist;
    }
    return null;
  }
}
