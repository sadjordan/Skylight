import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:just_audio/just_audio.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/albums/presentation/albums_view.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/playlists/data/playlist_repository.dart';
import 'package:skylight_mobile/features/playlists/domain/playlist.dart';
import 'package:skylight_mobile/features/player/application/audio_handler_provider.dart';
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
                      description: 'Create a playlist to organize your music.',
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
                    _SelectedPlaylistDetails(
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
    if (details == null || !mounted) {
      return;
    }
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
    if (details == null || !mounted) {
      return;
    }
    try {
      final repository = ref.read(playlistRepositoryProvider);
      await repository.updatePlaylist(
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

  Future<_PlaylistDetails?> _editDialog({Playlist? playlist}) {
    return showDialog<_PlaylistDetails>(
      context: context,
      builder: (context) => _PlaylistEditorDialog(playlist: playlist),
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
    if (shouldDelete != true || !mounted) {
      return;
    }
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
        child: _AddTracksSheet(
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
        'tracks': playableTracks.map(_trackMessage).toList(growable: false),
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
    if (!mounted) {
      return;
    }
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  Map<String, Object?> _trackMessage(MusicTrack track) => {
    'id': track.id,
    'syncId': track.syncId,
    'storageKey': track.storageKey,
    'localPath': track.localPath,
    'title': track.title,
    'fileStatus': track.fileStatus,
    'contentSha256': track.contentSha256,
    'artist': track.artist,
    'album': track.album,
    'durationMs': track.durationMs,
    'trackNumber': track.trackNumber,
    'discNumber': track.discNumber,
  };

  static Playlist? _findPlaylist(List<Playlist> items, String? syncId) {
    if (syncId == null) {
      return null;
    }
    for (final playlist in items) {
      if (playlist.syncId == syncId) {
        return playlist;
      }
    }
    return null;
  }
}

class _SelectedPlaylistDetails extends ConsumerWidget {
  const _SelectedPlaylistDetails({
    required this.playlist,
    required this.isActive,
    required this.onPlay,
    required this.onAddTracks,
    required this.onEdit,
    required this.onDelete,
    required this.onRemoveTrack,
  });

  final Playlist playlist;
  final bool isActive;
  final VoidCallback onPlay;
  final VoidCallback onAddTracks;
  final VoidCallback onEdit;
  final VoidCallback onDelete;
  final ValueChanged<MusicTrack> onRemoveTrack;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final tracks = ref.watch(playlistTracksProvider(playlist.syncId));
    return Card(
      margin: const EdgeInsets.only(top: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    playlist.name,
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                ),
                if (isActive)
                  const Chip(
                    avatar: Icon(Icons.graphic_eq, size: 18),
                    label: Text('Playing'),
                  ),
              ],
            ),
            Text(
              playlist.description.isEmpty
                  ? 'No description'
                  : playlist.description,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: 4),
            Text(
              '${playlist.trackCount} tracks · ${_formatDuration(playlist.durationMs)}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              children: [
                FilledButton.icon(
                  onPressed: playlist.trackCount == 0 ? null : onPlay,
                  icon: const Icon(Icons.play_arrow),
                  label: const Text('Play playlist'),
                ),
                OutlinedButton.icon(
                  onPressed: onAddTracks,
                  icon: const Icon(Icons.add),
                  label: const Text('Add tracks'),
                ),
                IconButton(
                  tooltip: 'Edit playlist',
                  onPressed: onEdit,
                  icon: const Icon(Icons.edit_outlined),
                ),
                IconButton(
                  tooltip: 'Delete playlist',
                  onPressed: onDelete,
                  icon: const Icon(Icons.delete_outline),
                ),
              ],
            ),
            const Divider(),
            tracks.when(
              data: (items) => items.isEmpty
                  ? const Padding(
                      padding: EdgeInsets.symmetric(vertical: 12),
                      child: Text('This playlist has no tracks yet.'),
                    )
                  : Column(
                      children: [
                        for (final track in items)
                          ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const Icon(Icons.music_note),
                            title: Text(
                              track.title,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                            subtitle: Text(
                              track.isAvailable
                                  ? track.artist ?? 'Unknown artist'
                                  : 'Audio file is missing',
                            ),
                            trailing: IconButton(
                              tooltip: 'Remove ${track.title}',
                              onPressed: () => onRemoveTrack(track),
                              icon: const Icon(Icons.remove_circle_outline),
                            ),
                          ),
                      ],
                    ),
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (_, _) => Row(
                children: [
                  const Expanded(
                    child: Text('Playlist tracks could not load.'),
                  ),
                  IconButton(
                    tooltip: 'Retry loading tracks',
                    onPressed: () =>
                        ref.invalidate(playlistTracksProvider(playlist.syncId)),
                    icon: const Icon(Icons.refresh),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  static String _formatDuration(int milliseconds) {
    final totalMinutes = milliseconds ~/ Duration.millisecondsPerMinute;
    final hours = totalMinutes ~/ 60;
    final minutes = totalMinutes % 60;
    return hours == 0 ? '${minutes}m' : '${hours}h ${minutes}m';
  }
}

class _AddTracksSheet extends ConsumerWidget {
  const _AddTracksSheet({required this.playlist, required this.onAdd});

  final Playlist playlist;
  final ValueChanged<MusicTrack> onAdd;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final libraryTracks = ref.watch(libraryTracksProvider);
    final playlistTracks = ref.watch(playlistTracksProvider(playlist.syncId));
    final existingIds =
        playlistTracks.asData?.value.map((track) => track.id).toSet() ??
        const <int>{};
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.all(16),
          child: Text(
            'Add tracks to ${playlist.name}',
            style: Theme.of(context).textTheme.titleLarge,
          ),
        ),
        Expanded(
          child: libraryTracks.when(
            data: (items) => items.isEmpty
                ? const Center(
                    child: Text('Import music before adding tracks.'),
                  )
                : ListView.builder(
                    itemCount: items.length,
                    itemBuilder: (context, index) {
                      final track = items[index];
                      final alreadyAdded = existingIds.contains(track.id);
                      return ListTile(
                        title: Text(track.title),
                        subtitle: Text(
                          track.isAvailable
                              ? track.artist ?? 'Unknown artist'
                              : 'Audio file is missing',
                        ),
                        trailing: IconButton(
                          tooltip: alreadyAdded
                              ? 'Already in playlist'
                              : 'Add ${track.title}',
                          onPressed: alreadyAdded || !track.isAvailable
                              ? null
                              : () => onAdd(track),
                          icon: Icon(
                            alreadyAdded
                                ? Icons.check
                                : !track.isAvailable
                                ? Icons.error_outline
                                : Icons.add_circle_outline,
                          ),
                        ),
                      );
                    },
                  ),
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (_, _) =>
                const Center(child: Text('The library could not be loaded.')),
          ),
        ),
      ],
    );
  }
}

class _PlaylistEditorDialog extends StatefulWidget {
  const _PlaylistEditorDialog({this.playlist});

  final Playlist? playlist;

  @override
  State<_PlaylistEditorDialog> createState() => _PlaylistEditorDialogState();
}

class _PlaylistEditorDialogState extends State<_PlaylistEditorDialog> {
  late final TextEditingController _nameController;
  late final TextEditingController _descriptionController;

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController(text: widget.playlist?.name ?? '');
    _descriptionController = TextEditingController(
      text: widget.playlist?.description ?? '',
    );
  }

  @override
  void dispose() {
    _nameController.dispose();
    _descriptionController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(
        widget.playlist == null ? 'Create playlist' : 'Edit playlist',
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: _nameController,
            autofocus: true,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(labelText: 'Name'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _descriptionController,
            minLines: 2,
            maxLines: 4,
            decoration: const InputDecoration(
              labelText: 'Description (optional)',
            ),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(
            context,
            _PlaylistDetails(
              name: _nameController.text,
              description: _descriptionController.text,
            ),
          ),
          child: const Text('Save'),
        ),
      ],
    );
  }
}

class _PlaylistDetails {
  const _PlaylistDetails({required this.name, required this.description});

  final String name;
  final String description;
}
