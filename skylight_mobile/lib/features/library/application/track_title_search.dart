import 'package:skylight_mobile/features/library/domain/music_track.dart';

abstract final class TrackTitleSearch {
  static List<MusicTrack> search(List<MusicTrack> tracks, String query) {
    final normalizedQuery = _normalize(query);
    if (normalizedQuery.isEmpty) {
      return tracks;
    }

    final queryWords = normalizedQuery.split(' ');
    final matches = <({MusicTrack track, int rank})>[];
    for (final track in tracks) {
      final title = _normalize(track.title);
      final words = title.split(' ');
      final titleMatch = title.contains(normalizedQuery);
      final fuzzyMatch =
          !titleMatch &&
          queryWords.every(
            (queryWord) => words.any((word) => _isNearMatch(queryWord, word)),
          );
      if (titleMatch || fuzzyMatch) {
        final rank = title == normalizedQuery
            ? 0
            : title.startsWith(normalizedQuery)
            ? 1
            : titleMatch
            ? 2
            : 3;
        matches.add((track: track, rank: rank));
      }
    }
    matches.sort((left, right) {
      final rankOrder = left.rank.compareTo(right.rank);
      return rankOrder != 0
          ? rankOrder
          : left.track.title.toLowerCase().compareTo(
              right.track.title.toLowerCase(),
            );
    });
    return matches.map((match) => match.track).toList(growable: false);
  }

  static bool _isNearMatch(String queryWord, String titleWord) {
    if (titleWord.contains(queryWord) || queryWord.contains(titleWord)) {
      return true;
    }
    final maxDistance = switch (queryWord.length) {
      < 4 => 0,
      < 8 => 1,
      _ => 2,
    };
    if ((queryWord.length - titleWord.length).abs() > maxDistance) {
      return false;
    }

    var previous = List<int>.generate(titleWord.length + 1, (index) => index);
    for (var queryIndex = 0; queryIndex < queryWord.length; queryIndex++) {
      final current = List<int>.filled(titleWord.length + 1, 0)
        ..[0] = queryIndex + 1;
      var rowMinimum = current[0];
      for (var titleIndex = 0; titleIndex < titleWord.length; titleIndex++) {
        final substitutionCost = queryWord[queryIndex] == titleWord[titleIndex]
            ? 0
            : 1;
        current[titleIndex + 1] = [
          current[titleIndex] + 1,
          previous[titleIndex + 1] + 1,
          previous[titleIndex] + substitutionCost,
        ].reduce((left, right) => left < right ? left : right);
        if (current[titleIndex + 1] < rowMinimum) {
          rowMinimum = current[titleIndex + 1];
        }
      }
      if (rowMinimum > maxDistance) {
        return false;
      }
      previous = current;
    }
    return previous.last <= maxDistance;
  }

  static String _normalize(String value) =>
      value.trim().toLowerCase().replaceAll(RegExp(r'\s+'), ' ');
}
