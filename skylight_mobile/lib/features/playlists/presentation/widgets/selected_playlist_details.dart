import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/playlists/domain/playlist.dart';
import 'package:skylight_mobile/shared/utils/duration_format.dart';

class SelectedPlaylistDetails extends ConsumerWidget {
  const SelectedPlaylistDetails({
    required this.playlist,
    required this.isActive,
    required this.onPlay,
    required this.onAddTracks,
    required this.onEdit,
    required this.onDelete,
    required this.onRemoveTrack,
    super.key,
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
              '${playlist.trackCount} tracks · ${formatDurationHm(playlist.durationMs)}',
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
}
