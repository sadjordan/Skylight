import 'dart:async';
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:just_audio/just_audio.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/library/application/local_music_library.dart';
import 'package:skylight_mobile/features/library/application/track_title_search.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/player/application/audio_handler_provider.dart';
import 'package:skylight_mobile/shared/widgets/feature_not_ready_state.dart';
import 'package:sqflite/sqflite.dart';

class LibraryScreen extends ConsumerStatefulWidget {
  const LibraryScreen({super.key});

  @override
  ConsumerState<LibraryScreen> createState() => _LibraryScreenState();
}

class _LibraryScreenState extends ConsumerState<LibraryScreen> {
  bool _isImporting = false;
  String _searchQuery = '';
  List<MusicTrack>? _lastSourceTracks;
  String? _lastSearchQuery;
  List<MusicTrack> _cachedVisibleTracks = const [];

  List<MusicTrack> _getVisibleTracks(List<MusicTrack> items) {
    if (identical(_lastSourceTracks, items) &&
        _lastSearchQuery == _searchQuery) {
      return _cachedVisibleTracks;
    }
    final result = TrackTitleSearch.search(items, _searchQuery);
    _lastSourceTracks = items;
    _lastSearchQuery = _searchQuery;
    _cachedVisibleTracks = result;
    return result;
  }

  @override
  Widget build(BuildContext context) {
    final tracks = ref.watch(libraryTracksProvider);
    final selectedPlaylistSyncId = ref
        .watch(selectedEditingPlaylistIdProvider)
        .asData
        ?.value;

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 12),
          child: Column(
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      'Music on this device',
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                  ),
                  IconButton(
                    tooltip: 'Refresh library',
                    onPressed: () => ref.invalidate(libraryTracksProvider),
                    icon: const Icon(Icons.refresh),
                  ),
                  FilledButton.icon(
                    onPressed: _isImporting ? null : _importAudio,
                    icon: _isImporting
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.add),
                    label: Text(_isImporting ? 'Importing' : 'Import music'),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              TextField(
                decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.search),
                  hintText: 'Search tracks by title',
                  border: OutlineInputBorder(),
                ),
                textInputAction: TextInputAction.search,
                onChanged: (value) => setState(() => _searchQuery = value),
              ),
            ],
          ),
        ),
        Expanded(
          child: tracks.when(
            data: (items) {
              if (items.isEmpty) {
                return const FeatureNotReadyState(
                  icon: Icons.library_music_outlined,
                  title: 'Your library is empty',
                  description:
                      'Import audio files from your device to start listening.',
                );
              }
              final visibleTracks = _getVisibleTracks(items);
              if (visibleTracks.isEmpty) {
                return const FeatureNotReadyState(
                  icon: Icons.search_off,
                  title: 'No matching tracks',
                  description: 'Try a different title or spelling.',
                );
              }
              return _TrackList(
                tracks: items,
                visibleTracks: visibleTracks,
                selectedPlaylistSyncId: selectedPlaylistSyncId,
                onPlay: _playTrack,
                onAddToQueue: _addToQueue,
                onAddToPlaylist: _addToPlaylist,
              );
            },
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (_, _) => Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Text('The music library could not be loaded.'),
                  const SizedBox(height: 12),
                  OutlinedButton(
                    onPressed: () => ref.invalidate(libraryTracksProvider),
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

  Future<void> _importAudio() async {
    setState(() => _isImporting = true);
    try {
      final result = await FilePicker.pickFiles(
        type: FileType.custom,
        allowedExtensions: LocalMusicLibrary.supportedExtensions.toList(),
        allowMultiple: true,
        withData: false,
      );
      if (result == null || result.files.isEmpty) {
        return;
      }

      final files = result.files
          .map((pickedFile) {
            final filePath = pickedFile.path;
            if (filePath == null) {
              throw const FormatException(
                'The selected audio file could not be accessed.',
              );
            }
            return File(filePath);
          })
          .toList(growable: false);

      final library = await ref.read(localMusicLibraryProvider.future);
      final summary = await library.importFiles(files);
      ref.invalidate(libraryTracksProvider);
      if (mounted) {
        _showMessage(_summaryMessage(summary));
      }
    } on PlatformException {
      if (mounted) {
        _showMessage('The file picker could not open. Please try again.');
      }
    } on FormatException catch (error) {
      if (mounted) {
        _showMessage(error.message);
      }
    } on FileSystemException {
      if (mounted) {
        _showMessage('A selected file could not be read or copied.');
      }
    } on DatabaseException {
      if (mounted) {
        _showMessage('The library could not save the imported track.');
      }
    } on StateError {
      if (mounted) {
        _showMessage('The selected file could not be safely imported.');
      }
    } finally {
      if (mounted) {
        setState(() => _isImporting = false);
      }
    }
  }

  Future<void> _playTrack(List<MusicTrack> tracks, int index) async {
    try {
      final handler = await ref.read(audioHandlerProvider.future);
      await handler.customAction('playTracks', {
        'tracks': tracks.map(_trackMessage).toList(growable: false),
        'initialIndex': index,
      });
      ref.invalidate(activePlaybackPlaylistIdProvider);
    } on PlatformException {
      if (mounted) {
        _showMessage('Playback could not start. Check the audio file.');
      }
    } on PlayerException catch (error) {
      if (mounted) {
        _showMessage(error.message ?? 'Playback could not start.');
      }
    } on DatabaseException {
      if (mounted) {
        _showMessage('Playback could not save the listening event.');
      }
    }
  }

  Future<void> _addToQueue(MusicTrack track) async {
    try {
      final handler = await ref.read(audioHandlerProvider.future);
      await handler.customAction('addQueueTrack', {
        'track': _trackMessage(track),
      });
      ref.invalidate(activePlaybackPlaylistIdProvider);
      if (mounted) {
        _showMessage('Added "${track.title}" to the queue.');
      }
    } on PlatformException {
      if (mounted) {
        _showMessage('The playback queue could not be updated.');
      }
    } on DatabaseException {
      if (mounted) {
        _showMessage('The queue could not be saved.');
      }
    }
  }

  Future<void> _addToPlaylist(MusicTrack track, String playlistSyncId) async {
    try {
      await ref
          .read(playlistRepositoryProvider)
          .addTrack(playlistSyncId, track.id);
      ref.invalidate(playlistTracksProvider(playlistSyncId));
      ref.invalidate(playlistsProvider);
      if (mounted) {
        _showMessage('Added "${track.title}" to the selected playlist.');
      }
    } on DatabaseException {
      if (mounted) {
        _showMessage('The selected playlist could not be updated.');
      }
    }
  }

  Map<String, Object?> _trackMessage(MusicTrack track) {
    return {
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
  }

  String _summaryMessage(ImportSummary summary) {
    final parts = <String>[];
    if (summary.imported > 0) {
      parts.add('Imported ${summary.imported}');
    }
    if (summary.restored > 0) {
      parts.add('restored ${summary.restored}');
    }
    if (summary.duplicates > 0) {
      parts.add('skipped ${summary.duplicates} exact duplicate(s)');
    }
    if (summary.metadataFallbacks > 0) {
      parts.add(
        '${summary.metadataFallbacks} file(s) used their file name as the title',
      );
    }
    return parts.isEmpty
        ? 'No new audio files were imported.'
        : '${parts.join('; ')}.';
  }

  void _showMessage(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }
}

class _TrackList extends StatelessWidget {
  const _TrackList({
    required this.tracks,
    required this.visibleTracks,
    required this.selectedPlaylistSyncId,
    required this.onPlay,
    required this.onAddToQueue,
    required this.onAddToPlaylist,
  });

  final List<MusicTrack> tracks;
  final List<MusicTrack> visibleTracks;
  final String? selectedPlaylistSyncId;
  final Future<void> Function(List<MusicTrack>, int) onPlay;
  final Future<void> Function(MusicTrack) onAddToQueue;
  final Future<void> Function(MusicTrack, String) onAddToPlaylist;

  @override
  Widget build(BuildContext context) {
    final playableTracks = tracks
        .where((item) => item.isAvailable)
        .toList(growable: false);
    final playableIndexById = <int, int>{
      for (var i = 0; i < playableTracks.length; i++) playableTracks[i].id: i,
    };

    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(12, 4, 12, 16),
      itemExtent: 73,
      itemCount: visibleTracks.length,
      itemBuilder: (context, index) {
        final track = visibleTracks[index];
        final playableIndex = playableIndexById[track.id] ?? -1;
        return Column(
          children: [
            Expanded(
              child: ListTile(
                leading: CircleAvatar(
                  backgroundColor: Theme.of(
                    context,
                  ).colorScheme.secondaryContainer,
                  foregroundColor: Theme.of(
                    context,
                  ).colorScheme.onSecondaryContainer,
                  child: const Icon(Icons.music_note),
                ),
                title: Text(
                  track.title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                subtitle: Text(
                  track.artist ?? track.album ?? 'Unknown artist',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                trailing: track.isAvailable
                    ? PopupMenuButton<String>(
                        tooltip: 'Actions for ${track.title}',
                        onSelected: (action) {
                          switch (action) {
                            case 'play':
                              if (playableIndex >= 0) {
                                unawaited(
                                  onPlay(playableTracks, playableIndex),
                                );
                              }
                            case 'queue':
                              unawaited(onAddToQueue(track));
                            case 'playlist':
                              final playlistSyncId = selectedPlaylistSyncId;
                              if (playlistSyncId != null) {
                                unawaited(
                                  onAddToPlaylist(track, playlistSyncId),
                                );
                              }
                          }
                        },
                        itemBuilder: (context) => [
                          const PopupMenuItem(
                            value: 'play',
                            child: Text('Play from here'),
                          ),
                          const PopupMenuItem(
                            value: 'queue',
                            child: Text('Add to queue'),
                          ),
                          if (selectedPlaylistSyncId != null)
                            const PopupMenuItem(
                              value: 'playlist',
                              child: Text('Add to selected playlist'),
                            ),
                        ],
                        child: const Icon(Icons.more_vert),
                      )
                    : const Tooltip(
                        message: 'Audio file is missing',
                        child: Icon(Icons.error_outline),
                      ),
                onTap: track.isAvailable
                    ? () => onPlay(playableTracks, playableIndex)
                    : null,
              ),
            ),
            if (index < visibleTracks.length - 1)
              const Divider(height: 1, indent: 72),
          ],
        );
      },
    );
  }
}
