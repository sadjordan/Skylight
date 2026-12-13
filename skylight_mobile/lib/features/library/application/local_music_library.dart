import 'dart:io';
import 'dart:isolate';

import 'package:audio_metadata_reader/audio_metadata_reader.dart';
import 'package:crypto/crypto.dart';
import 'package:path/path.dart' as path;
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/library/data/track_repository.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:sqflite/sqflite.dart';

class LocalMusicLibrary {
  LocalMusicLibrary({
    required AppDatabase database,
    required Directory musicDirectory,
  }) : _musicDirectory = musicDirectory,
       _tracks = TrackRepository(
         database: database,
         musicDirectory: musicDirectory,
       );

  static const supportedExtensions = {
    'mp3',
    'm4a',
    'aac',
    'flac',
    'wav',
    'ogg',
    'opus',
  };

  final Directory _musicDirectory;
  final TrackRepository _tracks;

  Future<List<MusicTrack>> getTracks() => _tracks.getTracks();

  Future<List<MusicTrack>> getTracksByIds(List<int> ids) =>
      _tracks.getTracksByIds(ids);

  Future<ImportSummary> importFiles(Iterable<File> files) async {
    var imported = 0;
    var duplicates = 0;
    var restored = 0;
    var metadataFallbacks = 0;

    await _musicDirectory.create(recursive: true);
    for (final source in files) {
      final result = await _importFile(source);
      switch (result) {
        case ImportFileResult.imported:
          imported++;
        case ImportFileResult.duplicate:
          duplicates++;
        case ImportFileResult.restored:
          restored++;
        case ImportFileResult.metadataFallback:
          imported++;
          metadataFallbacks++;
      }
    }

    return ImportSummary(
      imported: imported,
      duplicates: duplicates,
      restored: restored,
      metadataFallbacks: metadataFallbacks,
    );
  }

  Future<ImportFileResult> _importFile(File source) async {
    if (!await source.exists()) {
      throw FileSystemException('The selected file is no longer available.');
    }

    final extension = path
        .extension(source.path)
        .toLowerCase()
        .replaceFirst('.', '');
    if (!supportedExtensions.contains(extension)) {
      throw FormatException('Unsupported audio format: .$extension');
    }

    final hash = await sha256.bind(source.openRead()).first;
    final existing = await _tracks.findByContentHash(hash.toString());
    if (existing != null) {
      if (!await File(existing.localPath).exists()) {
        await _tracks.restoreFile(existing, source);
        return ImportFileResult.restored;
      }
      return ImportFileResult.duplicate;
    }

    final tags = await Isolate.run(() => _readTags(source.path));
    final title =
        _clean(tags['title'] as String?) ??
        path.basenameWithoutExtension(source.path);
    final artist = _clean(tags['artist'] as String?);
    final album = _clean(tags['album'] as String?);
    final storageKey = '${hash.toString()}.$extension';
    final destination = File(path.join(_musicDirectory.path, storageKey));
    var copiedFile = false;

    if (await destination.exists()) {
      final existingHash = await sha256.bind(destination.openRead()).first;
      if (existingHash != hash) {
        throw StateError(
          'A different audio file already uses this storage key.',
        );
      }
    } else {
      await source.copy(destination.path);
      copiedFile = true;
    }

    try {
      await _tracks.insertImportedTrack(
        storageKey: storageKey,
        contentSha256: hash.toString(),
        title: title,
        artist: artist,
        album: album,
        durationMs: tags['duration_ms'] as int?,
        trackNumber: tags['track_number'] as int?,
        discNumber: tags['disc_number'] as int?,
      );
    } on DatabaseException {
      if (copiedFile) {
        await destination.delete();
      }
      rethrow;
    }

    return tags['parsed'] == true
        ? ImportFileResult.imported
        : ImportFileResult.metadataFallback;
  }

  static Map<String, Object?> _readTags(String filePath) {
    try {
      final metadata = readMetadata(File(filePath), getImage: false);
      return {
        'parsed': true,
        'title': metadata.title,
        'artist': metadata.artist ?? metadata.albumArtist,
        'album': metadata.album,
        'duration_ms': metadata.duration?.inMilliseconds,
        'track_number': metadata.trackNumber,
        'disc_number': metadata.discNumber,
      };
    } on MetadataParserException {
      return {'parsed': false};
    } on NoMetadataParserException {
      return {'parsed': false};
    }
  }

  static String? _clean(String? value) {
    final cleaned = value?.trim();
    return cleaned == null || cleaned.isEmpty ? null : cleaned;
  }
}

enum ImportFileResult { imported, duplicate, restored, metadataFallback }

class ImportSummary {
  const ImportSummary({
    required this.imported,
    required this.duplicates,
    required this.restored,
    required this.metadataFallbacks,
  });

  final int imported;
  final int duplicates;
  final int restored;
  final int metadataFallbacks;
}
