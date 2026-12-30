import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/playlists/domain/playlist.dart';

class AddTracksSheet extends ConsumerWidget {
  const AddTracksSheet({
    required this.playlist,
    required this.onAdd,
    super.key,
  });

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
                    itemExtent: 80,
                    itemCount: items.length,
                    itemBuilder: (context, index) {
                      final track = items[index];
                      final alreadyAdded = existingIds.contains(track.id);
                      return ListTile(
                        title: Text(
                          track.title,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Text(
                          track.isAvailable
                              ? track.artist ?? 'Unknown artist'
                              : 'Audio file is missing',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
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
