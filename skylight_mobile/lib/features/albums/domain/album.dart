class Album {
  const Album({
    required this.id,
    required this.syncId,
    required this.title,
    required this.trackCount,
    required this.durationMs,
    this.artistName,
    this.releaseYear,
    this.artworkUri,
  });

  final int id;
  final String syncId;
  final String title;
  final String? artistName;
  final int? releaseYear;
  final String? artworkUri;
  final int trackCount;
  final int durationMs;
}
