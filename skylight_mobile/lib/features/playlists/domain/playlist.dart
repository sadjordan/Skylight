class Playlist {
  const Playlist({
    required this.id,
    required this.syncId,
    required this.name,
    required this.description,
    required this.trackCount,
    required this.durationMs,
  });

  final int id;
  final String syncId;
  final String name;
  final String description;
  final int trackCount;
  final int durationMs;
}
