import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

class LyricsLookupResult {
  const LyricsLookupResult({
    required this.status,
    this.plainLyrics,
    this.source,
  });

  final String status; // 'found', 'not_found', 'error'
  final String? plainLyrics;
  final String? source;
}

class LyricsLookupService {
  LyricsLookupService({http.Client? client})
    : _client = client ?? http.Client();

  final http.Client _client;
  static const _requestTimeout = Duration(seconds: 8);

  Future<LyricsLookupResult> lookup({
    required String title,
    String? artist,
  }) async {
    final cleanTitle = normalizeQueryPart(title);
    final cleanArtist = artist == null ? '' : normalizeQueryPart(artist);
    if (cleanTitle.isEmpty) {
      return const LyricsLookupResult(status: 'not_found');
    }

    var sawNetworkError = false;

    // 1. Primary provider: LRCLIB (keyless)
    try {
      final lrcLyrics = await _fetchFromLrclib(
        title: cleanTitle,
        artist: cleanArtist,
      );
      if (lrcLyrics != null) {
        return LyricsLookupResult(
          status: 'found',
          plainLyrics: lrcLyrics,
          source: 'lrclib',
        );
      }
    } on Exception {
      sawNetworkError = true;
    }

    // 2. Secondary provider: lyrics.ovh (keyless, requires artist + title)
    if (cleanArtist.isNotEmpty) {
      try {
        final ovhLyrics = await _fetchFromLyricsOvh(
          artist: cleanArtist,
          title: cleanTitle,
        );
        if (ovhLyrics != null) {
          return LyricsLookupResult(
            status: 'found',
            plainLyrics: ovhLyrics,
            source: 'lyrics_ovh',
          );
        }
      } on Exception {
        sawNetworkError = true;
      }
    }

    return LyricsLookupResult(
      status: sawNetworkError ? 'error' : 'not_found',
    );
  }

  Future<String?> _fetchFromLrclib({
    required String title,
    required String artist,
  }) async {
    if (artist.isNotEmpty) {
      final getUri = Uri.https('lrclib.net', '/api/get', {
        'artist_name': artist,
        'track_name': title,
      });
      final response = await _client.get(getUri).timeout(_requestTimeout);
      if (response.statusCode == 200) {
        final decoded = jsonDecode(response.body);
        if (decoded is Map) {
          final plain = decoded['plainLyrics'];
          if (plain is String && plain.trim().isNotEmpty) {
            return plain.trim();
          }
        }
      }
    }

    final searchUri = Uri.https('lrclib.net', '/api/search', {
      'q': artist.isNotEmpty ? '$artist $title' : title,
    });
    final searchResponse = await _client
        .get(searchUri)
        .timeout(_requestTimeout);
    if (searchResponse.statusCode != 200) {
      return null;
    }
    final decoded = jsonDecode(searchResponse.body);
    if (decoded is List) {
      for (final item in decoded) {
        if (item is Map) {
          final plain = item['plainLyrics'];
          if (plain is String && plain.trim().isNotEmpty) {
            return plain.trim();
          }
        }
      }
    }
    return null;
  }

  Future<String?> _fetchFromLyricsOvh({
    required String artist,
    required String title,
  }) async {
    final uri = Uri.https(
      'api.lyrics.ovh',
      '/v1/${Uri.encodeComponent(artist)}/${Uri.encodeComponent(title)}',
    );
    final response = await _client.get(uri).timeout(_requestTimeout);
    if (response.statusCode != 200) {
      return null;
    }
    final decoded = jsonDecode(response.body);
    if (decoded is Map) {
      final lyrics = decoded['lyrics'];
      if (lyrics is String && lyrics.trim().isNotEmpty) {
        return lyrics.trim();
      }
    }
    return null;
  }

  static String normalizeQueryPart(String raw) {
    var cleaned = raw.trim();
    cleaned = cleaned.replaceAll(
      RegExp(
        r'\s*[\(\[](?:official\s+)?(?:music\s+|lyric\s+|audio\s+|hd\s+|4k\s+)?(?:video|audio|lyrics?|visualizer|mv|remastered(?:\s+\d{4})?)[\)\]]',
        caseSensitive: false,
      ),
      '',
    );
    cleaned = cleaned.replaceAll(RegExp(r'\s+'), ' ').trim();
    return cleaned;
  }
}
