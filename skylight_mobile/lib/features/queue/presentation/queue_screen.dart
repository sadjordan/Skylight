import 'dart:async';

import 'package:audio_service/audio_service.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/player/application/audio_handler_provider.dart';
import 'package:skylight_mobile/shared/utils/snackbar.dart';
import 'package:skylight_mobile/shared/widgets/feature_not_ready_state.dart';
import 'package:sqflite/sqflite.dart';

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

              return StreamBuilder<int?>(
                stream: handler.playbackState
                    .map((state) => state.queueIndex)
                    .distinct(),
                initialData: handler.playbackState.value.queueIndex,
                builder: (context, playbackSnapshot) {
                  final currentIndex = playbackSnapshot.data;
                  return ReorderableListView.builder(
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    itemExtent: 82,
                    itemCount: queue.length,
                    itemBuilder: (context, index) {
                      final item = queue[index];
                      final isCurrent = index == currentIndex;
                      return Padding(
                        key: ValueKey('$index:${item.id}'),
                        padding: EdgeInsets.zero,
                        child: Column(
                          children: [
                            Expanded(
                              child: ListTile(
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
                              trailing: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  if (isCurrent)
                                    const Icon(
                                      Icons.graphic_eq,
                                      semanticLabel: 'Now playing',
                                    ),
                                  IconButton(
                                    tooltip: 'Remove ${item.title} from queue',
                                    onPressed: () => unawaited(
                                      _removeItem(context, ref, handler, index),
                                    ),
                                    icon: const Icon(
                                      Icons.remove_circle_outline,
                                    ),
                                  ),
                                  ReorderableDragStartListener(
                                    index: index,
                                    child: const Icon(Icons.drag_handle),
                                  ),
                                ],
                              ),
                              onTap: () =>
                                  unawaited(handler.skipToQueueItem(index)),
                              ),
                            ),
                            if (index < queue.length - 1)
                              const Divider(height: 1, indent: 72),
                          ],
                        ),
                      );
                    },
                    onReorderItem: (fromIndex, toIndex) {
                      unawaited(
                        _moveItem(context, handler, fromIndex, toIndex),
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

  Future<void> _removeItem(
    BuildContext context,
    WidgetRef ref,
    AudioHandler handler,
    int index,
  ) async {
    try {
      await handler.customAction('removeQueueItem', {'index': index});
      ref.invalidate(activePlaybackPlaylistIdProvider);
    } on RangeError {
      if (context.mounted) {
        _showMessage(context, 'That queue item is no longer available.');
      }
    } on DatabaseException {
      if (context.mounted) {
        _showMessage(context, 'The queue could not be saved.');
      }
    }
  }

  Future<void> _moveItem(
    BuildContext context,
    AudioHandler handler,
    int fromIndex,
    int toIndex,
  ) async {
    try {
      await handler.customAction('moveQueueItem', {
        'fromIndex': fromIndex,
        'toIndex': toIndex,
      });
    } on RangeError {
      if (context.mounted) {
        _showMessage(context, 'That queue item is no longer available.');
      }
    } on DatabaseException {
      if (context.mounted) {
        _showMessage(context, 'The queue could not be saved.');
      }
    }
  }

  void _showMessage(BuildContext context, String message) =>
      showAppSnackBar(context, message);
}
