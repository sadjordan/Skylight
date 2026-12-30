class ListeningSummary {
  const ListeningSummary({
    required this.totalPlays,
    required this.completedPlays,
    required this.totalSkips,
    required this.uniqueTracks,
  });

  final int totalPlays;
  final int completedPlays;
  final int totalSkips;
  final int uniqueTracks;
}

class TrackStat {
  const TrackStat({
    required this.trackSyncId,
    required this.title,
    required this.count,
    this.artist,
  });

  final String trackSyncId;
  final String title;
  final String? artist;
  final int count;
}
