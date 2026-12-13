import 'dart:async';

import 'package:audio_service/audio_service.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:skylight_mobile/features/player/application/audio_handler_provider.dart';
import 'package:skylight_mobile/shared/widgets/feature_not_ready_state.dart';

class QueueScreen extends ConsumerWidget {
  const QueueScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return ref
        .watch(audioHandlerProvider)
        .when(
          data: (handler) => StreamBuilder<List<MediaItem>>(
            stream: handler.queue,
            initialData: handler.queue.value,
            builder: (context, queueSnapshot) {
              final queue = queueSnapshot.data ?? const <MediaItem>[];
              if (queue.isEmpty) {
                return const FeatureNotReadyState(
                  icon: Icons.queue_music_outlined,
                  title: 'The queue is empty',
                  description:
                      'Choose a track from your library to start playing.',
                );
              }

              return StreamBuilder<PlaybackState>(
                stream: handler.playbackState,
                initialData: handler.playbackState.value,
                builder: (context, playbackSnapshot) {
                  final currentIndex = playbackSnapshot.data?.queueIndex;
                  return ListView.separated(
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    itemCount: queue.length,
                    separatorBuilder: (_, _) =>
                        const Divider(height: 1, indent: 72),
                    itemBuilder: (context, index) {
                      final item = queue[index];
                      final isCurrent = index == currentIndex;
                      return ListTile(
                        selected: isCurrent,
                        leading: CircleAvatar(
                          backgroundColor: isCurrent
                              ? Theme.of(context).colorScheme.primary
                              : Theme.of(context)
                                    .colorScheme
                                    .secondaryContainer,
                          foregroundColor: isCurrent
                              ? Theme.of(context).colorScheme.onPrimary
                              : Theme.of(context)
                                    .colorScheme
                                    .onSecondaryContainer,
                          child: Text('${index + 1}'),
                        ),
                        title: Text(
                          item.title,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Text(item.artist ?? 'Unknown artist'),
                        trailing: isCurrent
                            ? const Icon(Icons.graphic_eq)
                            : null,
                        onTap: () => unawaited(handler.skipToQueueItem(index)),
                      );
                    },
                  );
                },
              );
            },
          ),
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (_, _) => const Center(
            child: Text('The playback service could not be started.'),
          ),
        );
  }
}
