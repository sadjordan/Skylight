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

  Map<String, Object?> toPayload() => {
    'id': id,
    'syncId': syncId,
    'storageKey': storageKey,
    'localPath': localPath,
    'title': title,
    'fileStatus': fileStatus,
    'contentSha256': contentSha256,
    'artist': artist,
    'album': album,
    'durationMs': durationMs,
    'trackNumber': trackNumber,
    'discNumber': discNumber,
  };

  static MusicTrack fromPayload(Object? raw) {
    if (raw is! Map) {
      throw const FormatException('Invalid track payload.');
    }
    final id = raw['id'];
    final syncId = raw['syncId'];
    final storageKey = raw['storageKey'];
    final localPath = raw['localPath'];
    final title = raw['title'];
    if (id is! int ||
        syncId is! String ||
        storageKey is! String ||
        localPath is! String ||
        title is! String) {
      throw const FormatException('Track payload is missing required fields.');
    }
    return MusicTrack(
      id: id,
      syncId: syncId,
      storageKey: storageKey,
      localPath: localPath,
      title: title,
      fileStatus: raw['fileStatus'] is String
          ? raw['fileStatus'] as String
          : 'available',
      contentSha256: raw['contentSha256'] as String?,
      artist: raw['artist'] as String?,
      album: raw['album'] as String?,
      durationMs: raw['durationMs'] as int?,
      trackNumber: raw['trackNumber'] as int?,
      discNumber: raw['discNumber'] as int?,
    );
  }
}
