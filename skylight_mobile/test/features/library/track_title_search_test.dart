import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/features/library/application/track_title_search.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';

void main() {
  const tracks = [
    MusicTrack(
      id: 1,
      syncId: '1',
      storageKey: 'one.mp3',
      localPath: '/music/one.mp3',
      title: 'The Night We Met',
      fileStatus: 'available',
    ),
    MusicTrack(
      id: 2,
      syncId: '2',
      storageKey: 'two.mp3',
      localPath: '/music/two.mp3',
      title: 'Night Changes',
      fileStatus: 'available',
    ),
    MusicTrack(
      id: 3,
      syncId: '3',
      storageKey: 'three.mp3',
      localPath: '/music/three.mp3',
      title: 'Daylight',
      fileStatus: 'available',
    ),
  ];

  test('matches title case-insensitively and orders closer titles first', () {
    final results = TrackTitleSearch.search(tracks, 'NIGHT');

    expect(results.map((track) => track.title), [
      'Night Changes',
      'The Night We Met',
    ]);
  });

  test('tolerates a one-character typo in a title word', () {
    final results = TrackTitleSearch.search(tracks, 'nigt changes');

    expect(results.map((track) => track.title), ['Night Changes']);
  });

  test('returns all tracks for an empty query', () {
    expect(TrackTitleSearch.search(tracks, ' '), tracks);
  });
}
