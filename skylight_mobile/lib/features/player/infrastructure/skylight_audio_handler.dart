import 'dart:async';

import 'package:audio_service/audio_service.dart';
import 'package:just_audio/just_audio.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/statistics/data/listening_history_repository.dart';
import 'package:sqflite/sqflite.dart';

class SkylightAudioHandler extends BaseAudioHandler with SeekHandler {
  SkylightAudioHandler() {
    _subscriptions.add(
      _player.playbackEventStream.listen(_publishPlaybackState),
    );
    _subscriptions.add(_player.currentIndexStream.listen(_onCurrentIndex));
    _subscriptions.add(_player.playerStateStream.listen(_onPlayerState));
    _subscriptions.add(_player.errorStream.listen(_publishPlayerError));
  }

  final AudioPlayer _player = AudioPlayer();
  final List<StreamSubscription<dynamic>> _subscriptions = [];
  final Future<ListeningHistoryRepository> _historyRepository =
      _createHistoryRepository();
  List<MusicTrack> _tracks = const [];
  int? _currentIndex;
  String? _pendingTransitionEvent;
  bool _startRecordedForCurrentTrack = false;
  bool _completionRecordedForCurrentTrack = false;

  static Future<ListeningHistoryRepository> _createHistoryRepository() async {
    final database = await AppDatabase.openDefault();
    return ListeningHistoryRepository(Future.value(database));
  }

  @override
  Future<dynamic> customAction(
    String name, [
    Map<String, dynamic>? extras,
  ]) async {
    if (name == 'playTracks') {
      final rawTracks = extras?['tracks'];
      final initialIndex = extras?['initialIndex'];
      if (rawTracks is! List || rawTracks.isEmpty) {
        throw ArgumentError('A non-empty track list is required.');
      }
      if (initialIndex is! int ||
          initialIndex < 0 ||
          initialIndex >= rawTracks.length) {
        throw ArgumentError.value(initialIndex, 'initialIndex');
      }

      final tracks = rawTracks.map(_decodeTrack).toList(growable: false);
      await _loadTracks(tracks, initialIndex);
      return null;
    }

    if (name == 'dispose') {
      await stop();
      await Future.wait(
        _subscriptions.map((subscription) => subscription.cancel()),
      );
      await _player.dispose();
      return null;
    }

    return super.customAction(name, extras);
  }

  @override
  Future<void> play() async {
    final playback = _player.play();
    unawaited(
      playback.catchError((Object error, StackTrace stackTrace) {
        _publishUnexpectedError(error);
      }),
    );
  }

  @override
  Future<void> pause() => _player.pause();

  @override
  Future<void> stop() async {
    await _player.stop();
    await super.stop();
  }

  @override
  Future<void> seek(Duration position) => _player.seek(position);

  @override
  Future<void> skipToNext() async {
    if (!_player.hasNext) {
      return;
    }
    _pendingTransitionEvent = 'skip_next';
    await _player.seekToNext();
  }

  @override
  Future<void> skipToPrevious() async {
    if (!_player.hasPrevious) {
      return;
    }
    _pendingTransitionEvent = 'skip_previous';
    await _player.seekToPrevious();
  }

  @override
  Future<void> skipToQueueItem(int index) async {
    if (index < 0 || index >= _tracks.length) {
      throw RangeError.index(index, _tracks);
    }
    if (index == _currentIndex) {
      await seek(Duration.zero);
      return;
    }
    _pendingTransitionEvent = 'play_other';
    await _player.seek(Duration.zero, index: index);
  }

  @override
  Future<void> setRepeatMode(AudioServiceRepeatMode repeatMode) async {
    final loopMode = switch (repeatMode) {
      AudioServiceRepeatMode.one => LoopMode.one,
      AudioServiceRepeatMode.all ||
      AudioServiceRepeatMode.group => LoopMode.all,
      AudioServiceRepeatMode.none => LoopMode.off,
    };
    await _player.setLoopMode(loopMode);
    playbackState.add(playbackState.value.copyWith(repeatMode: repeatMode));
  }

  @override
  Future<void> setShuffleMode(AudioServiceShuffleMode shuffleMode) async {
    final enabled =
        shuffleMode == AudioServiceShuffleMode.all ||
        shuffleMode == AudioServiceShuffleMode.group;
    await _player.setShuffleModeEnabled(enabled);
    playbackState.add(playbackState.value.copyWith(shuffleMode: shuffleMode));
  }

  Future<void> _loadTracks(List<MusicTrack> tracks, int initialIndex) async {
    _tracks = List.unmodifiable(tracks);
    _currentIndex = null;
    _pendingTransitionEvent = null;
    _startRecordedForCurrentTrack = false;
    _completionRecordedForCurrentTrack = false;

    final items = tracks.map(_mediaItemFor).toList(growable: false);
    queue.add(items);
    await _player.setAudioSources(
      List.generate(
        tracks.length,
        (index) => AudioSource.uri(
          Uri.file(tracks[index].localPath),
          tag: items[index],
        ),
      ),
      initialIndex: initialIndex,
    );
    mediaItem.add(items[initialIndex]);
    await play();
  }

  void _onCurrentIndex(int? index) {
    final previousIndex = _currentIndex;
    if (previousIndex != null && previousIndex != index) {
      final previousTrack = _tracks[previousIndex];
      _recordHistory(
        previousTrack,
        _pendingTransitionEvent ?? 'track_completed',
      );
    }
    _pendingTransitionEvent = null;
    _currentIndex = index;
    _startRecordedForCurrentTrack = false;
    _completionRecordedForCurrentTrack = false;

    if (index != null && index >= 0 && index < queue.value.length) {
      mediaItem.add(queue.value[index]);
    }
  }

  void _onPlayerState(PlayerState state) {
    if (state.playing &&
        !_startRecordedForCurrentTrack &&
        _currentIndex != null) {
      _startRecordedForCurrentTrack = true;
      _recordHistory(_tracks[_currentIndex!], 'play_started');
    }
    if (state.processingState == ProcessingState.completed &&
        !_completionRecordedForCurrentTrack &&
        _currentIndex != null) {
      _completionRecordedForCurrentTrack = true;
      _recordHistory(_tracks[_currentIndex!], 'track_completed');
    }
  }

  void _publishPlaybackState(PlaybackEvent event) {
    final playerState = _player.playerState;
    final controls = [
      MediaControl.skipToPrevious,
      playerState.playing ? MediaControl.pause : MediaControl.play,
      MediaControl.skipToNext,
    ];
    playbackState.add(
      PlaybackState(
        controls: controls,
        systemActions: const {MediaAction.seek},
        androidCompactActionIndices: const [0, 1, 2],
        processingState: switch (playerState.processingState) {
          ProcessingState.idle => AudioProcessingState.idle,
          ProcessingState.loading => AudioProcessingState.loading,
          ProcessingState.buffering => AudioProcessingState.buffering,
          ProcessingState.ready => AudioProcessingState.ready,
          ProcessingState.completed => AudioProcessingState.completed,
        },
        playing: playerState.playing,
        updatePosition: event.updatePosition,
        bufferedPosition: event.bufferedPosition,
        speed: _player.speed,
        queueIndex: event.currentIndex,
      ),
    );
  }

  void _publishPlayerError(PlayerException error) {
    playbackState.add(
      playbackState.value.copyWith(
        processingState: AudioProcessingState.error,
        errorCode: error.code,
        errorMessage: error.message,
      ),
    );
  }

  void _publishUnexpectedError(Object error) {
    playbackState.add(
      playbackState.value.copyWith(
        processingState: AudioProcessingState.error,
        errorMessage: error.toString(),
      ),
    );
  }

  void _recordHistory(MusicTrack track, String eventType) {
    _historyRepository
        .then((repository) => repository.recordTrackEvent(track, eventType))
        .catchError((Object error, StackTrace stackTrace) {
          if (error is DatabaseException) {
            customEvent.add(
              'Playback continues, but listening history could not be saved.',
            );
            return;
          }
          Error.throwWithStackTrace(error, stackTrace);
        });
  }

  static MediaItem _mediaItemFor(MusicTrack track) {
    return MediaItem(
      id: track.syncId,
      title: track.title,
      artist: track.artist,
      album: track.album,
      duration: track.durationMs == null
          ? null
          : Duration(milliseconds: track.durationMs!),
      playable: track.isAvailable,
    );
  }

  static MusicTrack _decodeTrack(Object? raw) {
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
