import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:just_audio/just_audio.dart';
import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/albums/domain/album.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/player/application/audio_handler_provider.dart';
import 'package:skylight_mobile/shared/widgets/feature_not_ready_state.dart';
import 'package:sqflite/sqflite.dart';

class AlbumsView extends ConsumerStatefulWidget {
  const AlbumsView({super.key});

  @override
  ConsumerState<AlbumsView> createState() => _AlbumsViewState();
}

class _AlbumsViewState extends ConsumerState<AlbumsView> {
  int? _selectedAlbumId;

  @override
  Widget build(BuildContext context) {
    final albums = ref.watch(albumsProvider);

    return albums.when(
      data: (items) {
        if (items.isEmpty) {
          return ListView(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 20),
            children: const [
              FeatureNotReadyState(
                icon: Icons.album_outlined,
                title: 'No saved albums yet',
                description:
                    'Albums will appear here when you download albums or import tracks with album tags.',
              ),
            ],
          );
        }

        final selected = _findAlbum(items, _selectedAlbumId);
        return ListView(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 20),
          children: [
            for (final album in items)
              Card(
                child: ListTile(
                  selected: album.id == _selectedAlbumId,
                  leading: const Icon(Icons.album),
                  title: Text(album.title),
                  subtitle: Text(
                    '${album.artistName ?? 'Unknown artist'}'
                    '${album.releaseYear != null ? ' · ${album.releaseYear}' : ''}'
                    ' · ${album.trackCount} tracks',
                  ),
                  onTap: () => setState(() => _selectedAlbumId = album.id),
                ),
              ),
            if (selected != null)
              _AlbumDetailsCard(
                album: selected,
                onPlayAlbum: (tracks) => _playTracks(tracks, 0),
                onPlayTrack: (tracks, index) => _playTracks(tracks, index),
              ),
          ],
        );
      },
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (_, _) => Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text('Albums could not be loaded.'),
            const SizedBox(height: 12),
            OutlinedButton(
              onPressed: () => ref.invalidate(albumsProvider),
              child: const Text('Try again'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _playTracks(List<MusicTrack> tracks, int initialIndex) async {
    final playable = tracks.where((t) => t.isAvailable).toList(growable: false);
    if (playable.isEmpty) {
      _showMessage('No album tracks are currently available.');
      return;
    }
    final targetTrack = tracks[initialIndex];
    final playableIndex = playable.indexWhere((t) => t.id == targetTrack.id);
    try {
      final handler = await ref.read(audioHandlerProvider.future);
      await handler.customAction('playTracks', {
        'tracks': playable.map(_trackMessage).toList(growable: false),
        'initialIndex': playableIndex >= 0 ? playableIndex : 0,
      });
    } on PlatformException {
      _showMessage('Playback could not start. Check the audio files.');
    } on PlayerException catch (error) {
      _showMessage(error.message ?? 'Playback could not start.');
    } on DatabaseException {
      _showMessage('The playback queue could not be saved.');
    }
  }

  void _showMessage(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  static Album? _findAlbum(List<Album> items, int? albumId) {
    if (albumId == null) return null;
    for (final album in items) {
      if (album.id == albumId) return album;
    }
    return null;
  }

  static Map<String, Object?> _trackMessage(MusicTrack track) => {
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

class _AlbumDetailsCard extends ConsumerWidget {
  const _AlbumDetailsCard({
    required this.album,
    required this.onPlayAlbum,
    required this.onPlayTrack,
  });

  final Album album;
  final ValueChanged<List<MusicTrack>> onPlayAlbum;
  final void Function(List<MusicTrack> tracks, int index) onPlayTrack;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final tracks = ref.watch(albumTracksProvider(album.id));
    return Card(
      margin: const EdgeInsets.only(top: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(album.title, style: Theme.of(context).textTheme.titleLarge),
            Text(
              '${album.artistName ?? 'Unknown artist'}'
              '${album.releaseYear != null ? ' · ${album.releaseYear}' : ''}'
              ' · ${album.trackCount} tracks · ${_formatDuration(album.durationMs)}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            tracks.when(
              data: (items) => Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  FilledButton.icon(
                    onPressed: items.isEmpty ? null : () => onPlayAlbum(items),
                    icon: const Icon(Icons.play_arrow),
                    label: const Text('Play album'),
                  ),
                  const Divider(),
                  for (var index = 0; index < items.length; index++)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: Text(
                        items[index].trackNumber?.toString() ?? '${index + 1}',
                        style: Theme.of(context).textTheme.titleSmall,
                      ),
                      title: Text(
                        items[index].title,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      subtitle: Text(
                        items[index].isAvailable
                            ? items[index].artist ?? 'Unknown artist'
                            : 'Audio file is missing',
                      ),
                      onTap: items[index].isAvailable
                          ? () => onPlayTrack(items, index)
                          : null,
                    ),
                ],
              ),
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (_, _) => const Text('Album tracks could not load.'),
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
