import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/statistics/domain/listening_event.dart';
import 'package:skylight_mobile/features/statistics/domain/listening_stats.dart';

enum _StatsTab { history, topPlayed, mostSkipped }

class StatisticsScreen extends ConsumerStatefulWidget {
  const StatisticsScreen({super.key});

  @override
  ConsumerState<StatisticsScreen> createState() => _StatisticsScreenState();
}

class _StatisticsScreenState extends ConsumerState<StatisticsScreen> {
  _StatsTab _tab = _StatsTab.history;

  void _refreshAll() {
    ref.invalidate(listeningSummaryProvider);
    ref.invalidate(recentListeningEventsProvider);
    ref.invalidate(topPlayedTracksProvider);
    ref.invalidate(mostSkippedTracksProvider);
  }

  @override
  Widget build(BuildContext context) {
    final summary = ref.watch(listeningSummaryProvider);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Listening & Statistics'),
        actions: [
          IconButton(
            tooltip: 'Refresh statistics',
            onPressed: _refreshAll,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () async => _refreshAll(),
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            summary.when(
              data: (data) => _SummaryGrid(summary: data),
              loading: () => const Padding(
                padding: EdgeInsets.symmetric(vertical: 16),
                child: Center(child: CircularProgressIndicator()),
              ),
              error: (_, _) => const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('Statistics could not be loaded.'),
                ),
              ),
            ),
            const SizedBox(height: 16),
            SegmentedButton<_StatsTab>(
              segments: const [
                ButtonSegment(
                  value: _StatsTab.history,
                  label: Text('History'),
                ),
                ButtonSegment(
                  value: _StatsTab.topPlayed,
                  label: Text('Top Played'),
                ),
                ButtonSegment(
                  value: _StatsTab.mostSkipped,
                  label: Text('Skipped'),
                ),
              ],
              selected: {_tab},
              onSelectionChanged: (selection) {
                if (selection.isNotEmpty) {
                  setState(() => _tab = selection.single);
                }
              },
            ),
            const SizedBox(height: 12),
            switch (_tab) {
              _StatsTab.history => _HistoryList(
                events: ref.watch(recentListeningEventsProvider),
              ),
              _StatsTab.topPlayed => _TrackStatList(
                stats: ref.watch(topPlayedTracksProvider),
                emptyText: 'Play some tracks to see your most played songs.',
                unitLabel: 'plays',
              ),
              _StatsTab.mostSkipped => _TrackStatList(
                stats: ref.watch(mostSkippedTracksProvider),
                emptyText: 'No skips recorded yet.',
                unitLabel: 'skips',
              ),
            },
          ],
        ),
      ),
    );
  }
}

class _SummaryGrid extends StatelessWidget {
  const _SummaryGrid({required this.summary});

  final ListeningSummary summary;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        _MetricCard(label: 'Plays', value: '${summary.totalPlays}'),
        _MetricCard(label: 'Completed', value: '${summary.completedPlays}'),
        _MetricCard(label: 'Skips', value: '${summary.totalSkips}'),
        _MetricCard(label: 'Unique tracks', value: '${summary.uniqueTracks}'),
      ],
    );
  }
}

class _MetricCard extends StatelessWidget {
  const _MetricCard({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: (MediaQuery.sizeOf(context).width - 40) / 2,
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                value,
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              const SizedBox(height: 2),
              Text(label, style: Theme.of(context).textTheme.bodySmall),
            ],
          ),
        ),
      ),
    );
  }
}

class _HistoryList extends StatelessWidget {
  const _HistoryList({required this.events});

  final AsyncValue<List<ListeningEvent>> events;

  @override
  Widget build(BuildContext context) {
    return events.when(
      data: (items) {
        if (items.isEmpty) {
          return const Card(
            child: Padding(
              padding: EdgeInsets.all(16),
              child: Text('No listening history yet.'),
            ),
          );
        }
        return Column(
          children: [
            for (final event in items)
              Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  leading: Icon(_iconFor(event.eventType)),
                  title: Text(
                    event.titleSnapshot,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  subtitle: Text(
                    '${event.artistSnapshot ?? 'Unknown artist'} · '
                    '${_labelFor(event.eventType)} · ${_formatTimestamp(event.occurredAt)}',
                  ),
                ),
              ),
          ],
        );
      },
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (_, _) => const Text('History could not be loaded.'),
    );
  }

  static IconData _iconFor(String eventType) => switch (eventType) {
    'track_completed' => Icons.check_circle_outline,
    'skip_next' => Icons.skip_next,
    'skip_previous' => Icons.skip_previous,
    'play_other' => Icons.queue_music,
    _ => Icons.play_arrow,
  };

  static String _labelFor(String eventType) => switch (eventType) {
    'track_completed' => 'Completed',
    'play_started' => 'Played',
    'skip_next' => 'Skipped next',
    'skip_previous' => 'Skipped prev',
    'play_other' => 'Jumped',
    _ => eventType,
  };

  static String _formatTimestamp(String isoUtc) {
    final parsed = DateTime.tryParse(isoUtc)?.toLocal();
    if (parsed == null) return isoUtc;
    final month = parsed.month.toString().padLeft(2, '0');
    final day = parsed.day.toString().padLeft(2, '0');
    final hour = parsed.hour.toString().padLeft(2, '0');
    final minute = parsed.minute.toString().padLeft(2, '0');
    return '${parsed.year}-$month-$day $hour:$minute';
  }
}

class _TrackStatList extends StatelessWidget {
  const _TrackStatList({
    required this.stats,
    required this.emptyText,
    required this.unitLabel,
  });

  final AsyncValue<List<TrackStat>> stats;
  final String emptyText;
  final String unitLabel;

  @override
  Widget build(BuildContext context) {
    return stats.when(
      data: (items) {
        if (items.isEmpty) {
          return Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Text(emptyText),
            ),
          );
        }
        return Column(
          children: [
            for (var index = 0; index < items.length; index++)
              Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  leading: Text(
                    '#${index + 1}',
                    style: Theme.of(context).textTheme.titleSmall,
                  ),
                  title: Text(
                    items[index].title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  subtitle: Text(items[index].artist ?? 'Unknown artist'),
                  trailing: Text('${items[index].count} $unitLabel'),
                ),
              ),
          ],
        );
      },
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (_, _) => const Text('Stats could not be loaded.'),
    );
  }
}
