import 'dart:async';

import 'package:audio_service/audio_service.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:skylight_mobile/features/player/application/audio_handler_provider.dart';
import 'package:skylight_mobile/features/player/presentation/now_playing_sheet.dart';

class MiniPlayer extends ConsumerWidget {
  const MiniPlayer({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return ref
        .watch(audioHandlerProvider)
        .when(
          data: (handler) => StreamBuilder<MediaItem?>(
            stream: handler.mediaItem,
            initialData: handler.mediaItem.value,
            builder: (context, mediaSnapshot) {
              final item = mediaSnapshot.data;
              if (item == null) {
                return const SizedBox.shrink();
              }
              return StreamBuilder<PlaybackState>(
                stream: handler.playbackState,
                initialData: handler.playbackState.value,
                builder: (context, playbackSnapshot) {
                  final playback = playbackSnapshot.data;
                  return Material(
                    color: Theme.of(context).colorScheme.secondaryContainer,
                    child: InkWell(
                      onTap: () => showModalBottomSheet<void>(
                        context: context,
                        isScrollControlled: true,
                        useSafeArea: true,
                        builder: (_) => NowPlayingSheet(handler: handler),
                      ),
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
                        child: Row(
                          children: [
                            Icon(
                              Icons.music_note,
                              color: Theme.of(context)
                                  .colorScheme
                                  .onSecondaryContainer,
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text(
                                    item.title,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleSmall,
                                  ),
                                  Text(
                                    item.artist ?? 'Unknown artist',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: Theme.of(context)
                                        .textTheme
                                        .bodySmall,
                                  ),
                                ],
                              ),
                            ),
                            IconButton(
                              tooltip: playback?.playing == true
                                  ? 'Pause'
                                  : 'Play',
                              onPressed: playback?.playing == true
                                  ? () => unawaited(handler.pause())
                                  : () => unawaited(handler.play()),
                              icon: Icon(
                                playback?.playing == true
                                    ? Icons.pause
                                    : Icons.play_arrow,
                              ),
                            ),
                            IconButton(
                              tooltip: 'Next track',
                              onPressed: () => unawaited(handler.skipToNext()),
                              icon: const Icon(Icons.skip_next),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                },
              );
            },
          ),
          loading: () => const SizedBox.shrink(),
          error: (_, _) => const SizedBox.shrink(),
        );
  }
}
