import 'dart:async';

import 'package:audio_service/audio_service.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/lyrics/application/lyrics_auto_fetch_controller.dart';
import 'package:skylight_mobile/features/lyrics/domain/track_lyrics.dart';

class LyricsSheet extends ConsumerStatefulWidget {
  const LyricsSheet({required this.mediaItem, super.key});

  final MediaItem mediaItem;

  @override
  ConsumerState<LyricsSheet> createState() => _LyricsSheetState();
}

class _LyricsSheetState extends ConsumerState<LyricsSheet> {
  bool _isFetching = false;
  bool _autoFetchTriggered = false;
  String? _statusMessage;

  @override
  Widget build(BuildContext context) {
    final libraryTracks = ref.watch(libraryTracksProvider);
    final autoFetchEnabled =
        ref.watch(lyricsAutoFetchProvider).asData?.value ?? false;

    final track = _findTrack(libraryTracks.asData?.value, widget.mediaItem.id);
    if (track == null) {
      return SizedBox(
        height: MediaQuery.sizeOf(context).height * 0.72,
        child: const Center(
          child: Padding(
            padding: EdgeInsets.all(24),
            child: Text('Track metadata is not available for lyrics lookup.'),
          ),
        ),
      );
    }

    final lyricsAsync = ref.watch(trackLyricsProvider(track.id));
    final cached = lyricsAsync.asData?.value;

    if (autoFetchEnabled &&
        cached == null &&
        !lyricsAsync.isLoading &&
        !_isFetching &&
        !_autoFetchTriggered) {
      _autoFetchTriggered = true;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) {
          unawaited(_fetchLyrics(track));
        }
      });
    }

    return SizedBox(
      height: MediaQuery.sizeOf(context).height * 0.78,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Lyrics',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      Text(
                        '${track.title}${track.artist != null ? ' — ${track.artist}' : ''}',
                        style: Theme.of(context).textTheme.bodySmall,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),
                IconButton(
                  tooltip: 'Re-match artist & title',
                  onPressed: _isFetching ? null : () => _manualSearch(track),
                  icon: const Icon(Icons.edit_outlined),
                ),
                IconButton(
                  tooltip: 'Fetch lyrics',
                  onPressed: _isFetching ? null : () => _fetchLyrics(track),
                  icon: const Icon(Icons.refresh),
                ),
              ],
            ),
            if (_statusMessage != null) ...[
              const SizedBox(height: 6),
              Text(
                _statusMessage!,
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
            const Divider(),
            Expanded(
              child: _isFetching
                  ? const Center(child: CircularProgressIndicator())
                  : lyricsAsync.when(
                      data: (lyrics) => _buildLyricsBody(context, track, lyrics),
                      loading: () =>
                          const Center(child: CircularProgressIndicator()),
                      error: (_, _) => const Center(
                        child: Text('Cached lyrics could not be loaded.'),
                      ),
                    ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildLyricsBody(
    BuildContext context,
    MusicTrack track,
    TrackLyrics? lyrics,
  ) {
    if (lyrics != null && lyrics.hasLyrics) {
      return SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SelectableText(
              lyrics.plainLyrics!,
              style: Theme.of(
                context,
              ).textTheme.bodyLarge?.copyWith(height: 1.55),
            ),
            const SizedBox(height: 16),
            Text(
              'Source: ${lyrics.source ?? 'cached'}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ),
      );
    }

    final message = switch (lyrics?.status) {
      'not_found' => 'No lyrics were found for this track.',
      'error' => 'Could not reach lyrics providers. Check your connection.',
      _ => 'No cached lyrics yet.',
    };

    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(message, textAlign: TextAlign.center),
          const SizedBox(height: 16),
          FilledButton.icon(
            onPressed: () => _fetchLyrics(track),
            icon: const Icon(Icons.download),
            label: Text(lyrics == null ? 'Fetch lyrics' : 'Retry lookup'),
          ),
          const SizedBox(height: 8),
          TextButton.icon(
            onPressed: () => _manualSearch(track),
            icon: const Icon(Icons.search),
            label: const Text('Search with custom title/artist'),
          ),
        ],
      ),
    );
  }

  Future<void> _fetchLyrics(
    MusicTrack track, {
    String? customTitle,
    String? customArtist,
  }) async {
    setState(() {
      _isFetching = true;
      _statusMessage = 'Looking up lyrics...';
    });
    try {
      final result = await ref
          .read(lyricsLookupServiceProvider)
          .lookup(
            title: customTitle ?? track.title,
            artist: customArtist ?? track.artist,
          );
      await ref
          .read(lyricsRepositoryProvider)
          .save(
            trackId: track.id,
            status: result.status,
            plainLyrics: result.plainLyrics,
            source: result.source,
          );
      ref.invalidate(trackLyricsProvider(track.id));
      ref.invalidate(lyricsStatusCountsProvider);
      if (mounted) {
        setState(() {
          _statusMessage = switch (result.status) {
            'found' => 'Saved from ${result.source}.',
            'not_found' => 'No lyrics found.',
            _ => 'Network error while fetching lyrics.',
          };
        });
      }
    } finally {
      if (mounted) {
        setState(() => _isFetching = false);
      }
    }
  }

  Future<void> _manualSearch(MusicTrack track) async {
    final query = await showDialog<_LyricsQuery>(
      context: context,
      builder: (context) => _LyricsResetDialog(
        initialTitle: track.title,
        initialArtist: track.artist ?? '',
      ),
    );
    if (query == null || !mounted) return;
    await _fetchLyrics(
      track,
      customTitle: query.title,
      customArtist: query.artist,
    );
  }

  static MusicTrack? _findTrack(List<MusicTrack>? tracks, String syncId) {
    if (tracks == null) return null;
    for (final track in tracks) {
      if (track.syncId == syncId) return track;
    }
    return null;
  }
}

class _LyricsResetDialog extends StatefulWidget {
  const _LyricsResetDialog({
    required this.initialTitle,
    required this.initialArtist,
  });

  final String initialTitle;
  final String initialArtist;

  @override
  State<_LyricsResetDialog> createState() => _LyricsResetDialogState();
}

class _LyricsResetDialogState extends State<_LyricsResetDialog> {
  late final TextEditingController _titleController;
  late final TextEditingController _artistController;

  @override
  void initState() {
    super.initState();
    _titleController = TextEditingController(text: widget.initialTitle);
    _artistController = TextEditingController(text: widget.initialArtist);
  }

  @override
  void dispose() {
    _titleController.dispose();
    _artistController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Search lyrics'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: _titleController,
            decoration: const InputDecoration(labelText: 'Song title'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _artistController,
            decoration: const InputDecoration(labelText: 'Artist (optional)'),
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
            _LyricsQuery(
              title: _titleController.text.trim(),
              artist: _artistController.text.trim(),
            ),
          ),
          child: const Text('Search'),
        ),
      ],
    );
  }
}

class _LyricsQuery {
  const _LyricsQuery({required this.title, required this.artist});

  final String title;
  final String artist;
}
