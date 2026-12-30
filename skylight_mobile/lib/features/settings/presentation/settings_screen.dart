import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/lyrics/application/lyrics_auto_fetch_controller.dart';
import 'package:skylight_mobile/features/settings/application/reduce_motion_controller.dart';
import 'package:skylight_mobile/features/settings/application/theme_mode_controller.dart';
import 'package:skylight_mobile/features/statistics/presentation/statistics_screen.dart';

class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final themeMode = ref.watch(themeModeProvider).asData?.value;
    final autoFetchLyrics =
        ref.watch(lyricsAutoFetchProvider).asData?.value ?? false;
    final reduceMotion =
        ref.watch(reduceMotionProvider).asData?.value ?? false;
    final lyricsCounts = ref.watch(lyricsStatusCountsProvider).asData?.value;

    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        Text('Appearance', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Theme', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 12),
                SegmentedButton<ThemeMode>(
                  segments: const [
                    ButtonSegment(
                      value: ThemeMode.system,
                      label: Text('System'),
                    ),
                    ButtonSegment(value: ThemeMode.light, label: Text('Light')),
                    ButtonSegment(value: ThemeMode.dark, label: Text('Dark')),
                  ],
                  selected: {themeMode ?? ThemeMode.system},
                  onSelectionChanged: (selection) {
                    if (selection.isNotEmpty) {
                      ref
                          .read(themeModeProvider.notifier)
                          .setThemeMode(selection.single);
                    }
                  },
                ),
                const SizedBox(height: 8),
                Text(
                  'Your choice is saved on this device.',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const Divider(height: 24),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Reduce animations & effects'),
                  subtitle: const Text(
                    'Disables page transitions, ripples, and animations for smoother performance on older devices.',
                  ),
                  value: reduceMotion,
                  onChanged: (enabled) {
                    ref.read(reduceMotionProvider.notifier).setEnabled(enabled);
                  },
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 24),
        Text('Lyrics', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        Card(
          child: Column(
            children: [
              SwitchListTile(
                title: const Text('Auto-fetch lyrics'),
                subtitle: const Text(
                  'Off by default: fetch lyrics on demand, then cache them.',
                ),
                value: autoFetchLyrics,
                onChanged: (enabled) {
                  ref.read(lyricsAutoFetchProvider.notifier).setEnabled(enabled);
                },
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.lyrics_outlined),
                title: const Text('Lyrics cache status'),
                subtitle: Text(
                  lyricsCounts == null
                      ? 'Loading...'
                      : '${lyricsCounts.cached} cached · '
                            '${lyricsCounts.pending} pending · '
                            '${lyricsCounts.failed} failed',
                ),
                trailing: TextButton(
                  onPressed: () async {
                    final cleared = await ref
                        .read(lyricsRepositoryProvider)
                        .clearFailed();
                    ref.invalidate(lyricsStatusCountsProvider);
                    if (context.mounted) {
                      ScaffoldMessenger.of(context)
                        ..hideCurrentSnackBar()
                        ..showSnackBar(
                          SnackBar(
                            content: Text(
                              cleared == 0
                                  ? 'No failed lyrics entries to reset.'
                                  : 'Cleared $cleared failed lyrics entry(ies) for retry.',
                            ),
                          ),
                        );
                    }
                  },
                  child: const Text('Retry failed'),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 24),
        Text(
          'Library & Statistics',
          style: Theme.of(context).textTheme.titleLarge,
        ),
        const SizedBox(height: 12),
        Card(
          child: Column(
            children: [
              ListTile(
                leading: const Icon(Icons.bar_chart),
                title: const Text('Listening & Statistics'),
                subtitle: const Text(
                  'Recent history, top played, and most skipped tracks',
                ),
                trailing: const Icon(Icons.chevron_right),
                onTap: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => const StatisticsScreen(),
                    ),
                  );
                },
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.refresh),
                title: const Text('Refresh library & stats'),
                subtitle: const Text(
                  'Re-check local files and reload playlists, albums, and stats',
                ),
                onTap: () {
                  ref.invalidate(libraryTracksProvider);
                  ref.invalidate(albumsProvider);
                  ref.invalidate(playlistsProvider);
                  ref.invalidate(listeningSummaryProvider);
                  ref.invalidate(recentListeningEventsProvider);
                  ref.invalidate(topPlayedTracksProvider);
                  ref.invalidate(mostSkippedTracksProvider);
                  ref.invalidate(lyricsStatusCountsProvider);
                  ScaffoldMessenger.of(context)
                    ..hideCurrentSnackBar()
                    ..showSnackBar(
                      const SnackBar(
                        content: Text('Library, albums, and stats refreshed.'),
                      ),
                    );
                },
              ),
            ],
          ),
        ),
        const SizedBox(height: 24),
        Text('Help', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        Card(
          child: ListTile(
            leading: const Icon(Icons.help_outline),
            title: const Text('Guide & tips'),
            subtitle: const Text(
              'Playback controls, playlists, lyrics, and background playback tips',
            ),
            onTap: () => _showHelpDialog(context),
          ),
        ),
      ],
    );
  }

  void _showHelpDialog(BuildContext context) {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Skylight Mobile Help'),
        content: const SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text('• Library: Import local audio files and tap to play.'),
              SizedBox(height: 8),
              Text('• Queue: View, reorder, or remove upcoming songs.'),
              SizedBox(height: 8),
              Text(
                '• Playlists & Albums: Switch between playlists and saved albums with the toggle at the top.',
              ),
              SizedBox(height: 8),
              Text(
                '• Lyrics: Open Now Playing and tap the lyrics icon. Defaults to on-demand lookup (LRCLIB → lyrics.ovh) and caches results.',
              ),
              SizedBox(height: 8),
              Text(
                '• Background playback: On Android, set battery usage for Skylight Mobile to Unrestricted and allow notifications so playback keeps running while the screen is off.',
              ),
            ],
          ),
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Close'),
          ),
        ],
      ),
    );
  }
}
