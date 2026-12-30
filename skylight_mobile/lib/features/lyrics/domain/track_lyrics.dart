class TrackLyrics {
  const TrackLyrics({
    required this.trackId,
    required this.status,
    required this.fetchedAt,
    this.plainLyrics,
    this.source,
  });

  final int trackId;
  final String? plainLyrics;
  final String? source;
  final String status; // 'found', 'not_found', 'error'
  final String fetchedAt;

  bool get hasLyrics =>
      status == 'found' && plainLyrics != null && plainLyrics!.trim().isNotEmpty;
}

class LyricsStatusCounts {
  const LyricsStatusCounts({
    required this.cached,
    required this.pending,
    required this.failed,
  });

  final int cached;
  final int pending;
  final int failed;
}
