import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:skylight_mobile/features/lyrics/application/lyrics_lookup_service.dart';

void main() {
  test('normalizes noisy video/lyric suffixes before lookup', () {
    expect(
      LyricsLookupService.normalizeQueryPart('Song Name (Official Lyric Video)'),
      'Song Name',
    );
    expect(
      LyricsLookupService.normalizeQueryPart('Track [Official Audio]'),
      'Track',
    );
  });

  test('uses LRCLIB first when available', () async {
    final client = MockClient((request) async {
      expect(request.url.host, 'lrclib.net');
      return http.Response(
        jsonEncode({'plainLyrics': 'Hello from LRCLIB'}),
        200,
      );
    });
    final service = LyricsLookupService(client: client);

    final result = await service.lookup(title: 'Song (Official Video)', artist: 'Artist');
    expect(result.status, 'found');
    expect(result.source, 'lrclib');
    expect(result.plainLyrics, 'Hello from LRCLIB');
  });

  test('falls back to lyrics.ovh when LRCLIB returns no match', () async {
    final client = MockClient((request) async {
      if (request.url.host == 'lrclib.net') {
        return http.Response(
          request.url.path == '/api/search' ? '[]' : '{}',
          request.url.path == '/api/search' ? 200 : 404,
        );
      }
      expect(request.url.host, 'api.lyrics.ovh');
      return http.Response(
        jsonEncode({'lyrics': 'Hello from lyrics.ovh'}),
        200,
      );
    });
    final service = LyricsLookupService(client: client);

    final result = await service.lookup(title: 'Song', artist: 'Artist');
    expect(result.status, 'found');
    expect(result.source, 'lyrics_ovh');
    expect(result.plainLyrics, 'Hello from lyrics.ovh');
  });

  test('returns error status on network failures', () async {
    final client = MockClient((request) async {
      throw const SocketException('Offline');
    });
    final service = LyricsLookupService(client: client);

    final result = await service.lookup(title: 'Song', artist: 'Artist');
    expect(result.status, 'error');
    expect(result.plainLyrics, isNull);
  });
}
