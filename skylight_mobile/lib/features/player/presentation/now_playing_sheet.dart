import 'dart:async';
import 'dart:math' as math;

import 'package:audio_service/audio_service.dart';
import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/features/lyrics/presentation/lyrics_sheet.dart';

class NowPlayingSheet extends StatefulWidget {
  const NowPlayingSheet({required this.handler, super.key});

  final AudioHandler handler;

  @override
  State<NowPlayingSheet> createState() => _NowPlayingSheetState();
}

class _NowPlayingSheetState extends State<NowPlayingSheet> {
  double? _seekValue;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: MediaQuery.sizeOf(context).height * 0.86,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(24, 20, 24, 28),
        child: StreamBuilder<MediaItem?>(
          stream: widget.handler.mediaItem,
          initialData: widget.handler.mediaItem.value,
          builder: (context, mediaSnapshot) {
            final item = mediaSnapshot.data;
            if (item == null) {
              return const Center(child: Text('No track is playing.'));
            }
            return Column(
              children: [
                Container(
                  width: 220,
                  height: 220,
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.secondaryContainer,
                    borderRadius: BorderRadius.circular(28),
                  ),
                  child: Icon(
                    Icons.music_note,
                    size: 96,
                    color: Theme.of(context).colorScheme.onSecondaryContainer,
                    semanticLabel: 'Album artwork unavailable',
                  ),
                ),
                const SizedBox(height: 32),
                Text(
                  item.title,
                  style: Theme.of(context).textTheme.headlineSmall,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 8),
                Text(
                  item.artist ?? 'Unknown artist',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                if (item.album != null) ...[
                  const SizedBox(height: 4),
                  Text(
                    item.album!,
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                ],
                const Spacer(),
                StreamBuilder<Duration>(
                  stream: AudioService.position,
                  initialData: Duration.zero,
                  builder: (context, positionSnapshot) {
                    final duration = item.duration ?? Duration.zero;
                    final maximum = math.max(1, duration.inMilliseconds);
                    final position =
                        _seekValue ??
                        positionSnapshot.data?.inMilliseconds.toDouble() ??
                        0;
                    return Column(
                      children: [
                        Slider(
                          value: position.clamp(0, maximum).toDouble(),
                          max: maximum.toDouble(),
                          onChangeStart: (value) {
                            setState(() => _seekValue = value);
                          },
                          onChanged: duration == Duration.zero
                              ? null
                              : (value) => setState(() => _seekValue = value),
                          onChangeEnd: duration == Duration.zero
                              ? null
                              : (value) {
                                  setState(() => _seekValue = null);
                                  unawaited(
                                    widget.handler.seek(
                                      Duration(milliseconds: value.round()),
                                    ),
                                  );
                                },
                        ),
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 12),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                _formatTime(
                                  Duration(milliseconds: position.round()),
                                ),
                              ),
                              Text(_formatTime(duration)),
                            ],
                          ),
                        ),
                      ],
                    );
                  },
                ),
                const SizedBox(height: 12),
                StreamBuilder<PlaybackState>(
                  stream: widget.handler.playbackState,
                  initialData: widget.handler.playbackState.value,
                  builder: (context, stateSnapshot) {
                    final playbackState = stateSnapshot.data;
                    final isPlaying = playbackState?.playing ?? false;
                    final repeatMode =
                        playbackState?.repeatMode ??
                        AudioServiceRepeatMode.none;
                    final shuffleEnabled =
                        playbackState?.shuffleMode ==
                        AudioServiceShuffleMode.all;
                    return Column(
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            IconButton(
                              tooltip: 'Previous track',
                              onPressed: () =>
                                  unawaited(widget.handler.skipToPrevious()),
                              icon: const Icon(Icons.skip_previous),
                              iconSize: 36,
                            ),
                            const SizedBox(width: 24),
                            FilledButton(
                              onPressed: isPlaying
                                  ? () => unawaited(widget.handler.pause())
                                  : () => unawaited(widget.handler.play()),
                              style: FilledButton.styleFrom(
                                minimumSize: const Size(72, 72),
                                shape: const CircleBorder(),
                              ),
                              child: Icon(
                                isPlaying ? Icons.pause : Icons.play_arrow,
                                size: 36,
                              ),
                            ),
                            const SizedBox(width: 24),
                            IconButton(
                              tooltip: 'Next track',
                              onPressed: () =>
                                  unawaited(widget.handler.skipToNext()),
                              icon: const Icon(Icons.skip_next),
                              iconSize: 36,
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            IconButton(
                              tooltip: switch (repeatMode) {
                                AudioServiceRepeatMode.none => 'Repeat off',
                                AudioServiceRepeatMode.all ||
                                AudioServiceRepeatMode.group => 'Repeat all',
                                AudioServiceRepeatMode.one => 'Repeat one',
                              },
                              isSelected:
                                  repeatMode != AudioServiceRepeatMode.none,
                              onPressed: () {
                                final nextMode = switch (repeatMode) {
                                  AudioServiceRepeatMode.none =>
                                    AudioServiceRepeatMode.all,
                                  AudioServiceRepeatMode.all ||
                                  AudioServiceRepeatMode.group =>
                                    AudioServiceRepeatMode.one,
                                  AudioServiceRepeatMode.one =>
                                    AudioServiceRepeatMode.none,
                                };
                                unawaited(
                                  widget.handler.setRepeatMode(nextMode),
                                );
                              },
                              icon: Icon(
                                repeatMode == AudioServiceRepeatMode.one
                                    ? Icons.repeat_one
                                    : Icons.repeat,
                              ),
                            ),
                            IconButton(
                              tooltip: shuffleEnabled
                                  ? 'Turn shuffle off'
                                  : 'Turn shuffle on',
                              isSelected: shuffleEnabled,
                              onPressed: () => unawaited(
                                widget.handler.setShuffleMode(
                                  shuffleEnabled
                                      ? AudioServiceShuffleMode.none
                                      : AudioServiceShuffleMode.all,
                                ),
                              ),
                              icon: const Icon(Icons.shuffle),
                            ),
                            IconButton(
                              tooltip: 'Lyrics',
                              onPressed: () => showModalBottomSheet<void>(
                                context: context,
                                isScrollControlled: true,
                                useSafeArea: true,
                                builder: (_) => LyricsSheet(mediaItem: item),
                              ),
                              icon: const Icon(Icons.lyrics_outlined),
                            ),
                          ],
                        ),
                      ],
                    );
                  },
                ),
                const Spacer(),
              ],
            );
          },
        ),
      ),
    );
  }

  String _formatTime(Duration duration) {
    final minutes = duration.inMinutes;
    final seconds = duration.inSeconds.remainder(60).toString().padLeft(2, '0');
    return '$minutes:$seconds';
  }
}
