class MusicTrack {
  const MusicTrack({
    required this.id,
    required this.syncId,
    required this.storageKey,
    required this.localPath,
    required this.title,
    required this.fileStatus,
    this.contentSha256,
    this.artist,
    this.album,
    this.durationMs,
    this.trackNumber,
    this.discNumber,
  });

  final int id;
  final String syncId;
  final String storageKey;
  final String localPath;
  final String title;
  final String fileStatus;
  final String? contentSha256;
  final String? artist;
  final String? album;
  final int? durationMs;
  final int? trackNumber;
  final int? discNumber;

  bool get isAvailable => fileStatus == 'available';
}
