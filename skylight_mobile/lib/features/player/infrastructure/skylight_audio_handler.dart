import 'dart:async';
import 'dart:io';

import 'package:audio_service/audio_service.dart';
import 'package:just_audio/just_audio.dart';
import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/features/library/data/track_repository.dart';
import 'package:skylight_mobile/features/library/domain/music_track.dart';
import 'package:skylight_mobile/features/player/domain/previous_track_policy.dart';
import 'package:skylight_mobile/features/queue/domain/queue_index_policy.dart';
import 'package:skylight_mobile/features/queue/data/queue_repository.dart';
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
    _subscriptions.add(_player.loopModeStream.listen(_publishLoopMode));
    _subscriptions.add(
      _player.shuffleModeEnabledStream.listen(_publishShuffleMode),
    );
    _positionPersistenceTimer = Timer.periodic(
      const Duration(seconds: 5),
      (_) {
        if (_player.playing) {
          _persistQueuePosition();
        }
      },
    );
  }

  final AudioPlayer _player = AudioPlayer();
  final List<StreamSubscription<dynamic>> _subscriptions = [];
  final Future<AppDatabase> _database = AppDatabase.openDefault();
  late final Future<ListeningHistoryRepository> _historyRepository = _database
      .then((database) => ListeningHistoryRepository(Future.value(database)));
  late final Future<QueueRepository> _queueRepository = _database.then(
    (database) => QueueRepository(Future.value(database)),
  );
  late final Future<TrackRepository> _trackRepository =
      _createTrackRepository();
  final PreviousTrackPolicy _previousTrackPolicy = const PreviousTrackPolicy();
  Timer? _positionPersistenceTimer;
  List<MusicTrack> _tracks = const [];
  int? _currentIndex;
  String? _activePlaylistSyncId;
  String? _pendingTransitionEvent;
  bool _startRecordedForCurrentTrack = false;
  bool _completionRecordedForCurrentTrack = false;
  bool _queueRestored = false;

  Future<TrackRepository> _createTrackRepository() async {
    final documentsDirectory = await getApplicationDocumentsDirectory();
    return TrackRepository(
      database: await _database,
      musicDirectory: Directory(path.join(documentsDirectory.path, 'music')),
    );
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

    if (name == 'playPlaylist') {
      final rawTracks = extras?['tracks'];
      final playlistSyncId = extras?['playlistSyncId'];
      if (rawTracks is! List ||
          rawTracks.isEmpty ||
          playlistSyncId is! String) {
        throw const FormatException('A playlist and its tracks are required.');
      }
      final tracks = rawTracks.map(_decodeTrack).toList(growable: false);
      await _loadTracks(tracks, 0, activePlaylistSyncId: playlistSyncId);
      return null;
    }

    if (name == 'addQueueTrack') {
      final track = _decodeTrack(extras?['track']);
      final tracks = [..._tracks, track];
      await _replaceQueue(
        tracks,
        currentIndex: _currentIndex ?? 0,
        position: _currentIndex == null ? Duration.zero : _player.position,
        wasPlaying: _player.playing,
        activePlaylistSyncId: null,
      );
      return null;
    }

    if (name == 'removeQueueItem') {
      final index = extras?['index'];
      if (index is! int) {
        throw ArgumentError.value(index, 'index');
      }
      await _removeQueueItem(index);
      return null;
    }

    if (name == 'moveQueueItem') {
      final fromIndex = extras?['fromIndex'];
      final toIndex = extras?['toIndex'];
      if (fromIndex is! int || toIndex is! int) {
        throw ArgumentError('Queue indices must be integers.');
      }
      await _moveQueueItem(fromIndex, toIndex);
      return null;
    }

    if (name == 'restoreQueue') {
      await _restoreQueue();
      return null;
    }

    if (name == 'dispose') {
      await stop();
      _positionPersistenceTimer?.cancel();
      await Future.wait(
        _subscriptions.map((subscription) => subscription.cancel()),
      );
      await _player.dispose();
      await (await _database).close();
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
  Future<void> pause() async {
    await _player.pause();
    _persistQueuePosition();
  }

  @override
  Future<void> stop() async {
    await _player.stop();
    await super.stop();
    await _persistQueue();
  }

  @override
  Future<void> seek(Duration position) async {
    await _player.seek(position);
    _persistQueuePosition();
  }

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
    if (_previousTrackPolicy.shouldRestartCurrent(
      position: _player.position,
      hasPrevious: _player.hasPrevious,
    )) {
      await _player.seek(Duration.zero);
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
    await (await _queueRepository).saveModes(
      repeatMode: _repeatModeString(loopMode),
      shuffleEnabled: _player.shuffleModeEnabled,
    );
  }

  @override
  Future<void> setShuffleMode(AudioServiceShuffleMode shuffleMode) async {
    final enabled =
        shuffleMode == AudioServiceShuffleMode.all ||
        shuffleMode == AudioServiceShuffleMode.group;
    await _player.setShuffleModeEnabled(enabled);
    playbackState.add(playbackState.value.copyWith(shuffleMode: shuffleMode));
    await (await _queueRepository).saveModes(
      repeatMode: _repeatModeString(_player.loopMode),
      shuffleEnabled: enabled,
    );
  }

  Future<void> _loadTracks(
    List<MusicTrack> tracks,
    int initialIndex, {
    String? activePlaylistSyncId,
  }) async {
    _tracks = List.unmodifiable(tracks);
    _currentIndex = null;
    _activePlaylistSyncId = activePlaylistSyncId;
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
    _currentIndex = initialIndex;
    mediaItem.add(items[initialIndex]);
    await _persistQueue();
    await play();
  }

  Future<void> _restoreQueue() async {
    if (_queueRestored) {
      return;
    }
    final state = await (await _queueRepository).load();
    await _player.setLoopMode(_loopModeFor(state.repeatMode));
    await _player.setShuffleModeEnabled(state.shuffleEnabled);
    if (state.trackIds.isEmpty) {
      _queueRestored = true;
      return;
    }

    final tracks = await (await _trackRepository).getTracksByIds(
      state.trackIds,
    );
    final availableById = {for (final track in tracks) track.id: track};
    final restored = <MusicTrack>[];
    int? restoredCurrentIndex;
    for (var index = 0; index < state.trackIds.length; index++) {
      final track = availableById[state.trackIds[index]];
      if (track == null) {
        continue;
      }
      if (index == state.currentIndex) {
        restoredCurrentIndex = restored.length;
      }
      restored.add(track);
    }

    if (restored.isEmpty) {
      await _persistEmptyQueue();
      _queueRestored = true;
      return;
    }
    _tracks = List.unmodifiable(restored);
    _currentIndex = restoredCurrentIndex ?? 0;
    _activePlaylistSyncId = state.activePlaylistSyncId;
    final items = restored.map(_mediaItemFor).toList(growable: false);
    queue.add(items);
    await _player.setAudioSources(
      List.generate(
        restored.length,
        (index) => AudioSource.uri(
          Uri.file(restored[index].localPath),
          tag: items[index],
        ),
      ),
      initialIndex: _currentIndex,
      initialPosition: Duration(milliseconds: state.positionMs),
    );
    mediaItem.add(items[_currentIndex!]);
    if (restored.length != state.trackIds.length ||
        _currentIndex != state.currentIndex) {
      await _persistQueue();
    }
    _queueRestored = true;
  }

  Future<void> _removeQueueItem(int index) async {
    if (index < 0 || index >= _tracks.length) {
      throw RangeError.index(index, _tracks);
    }
    final currentIndex = _currentIndex;
    final tracks = [..._tracks]..removeAt(index);
    if (tracks.isEmpty) {
      await _persistEmptyQueue();
      await _player.stop();
      _tracks = const [];
      _currentIndex = null;
      _activePlaylistSyncId = null;
      queue.add(const []);
      mediaItem.add(null);
      return;
    }

    final nextCurrentIndex = QueueIndexPolicy.afterRemove(
      currentIndex: currentIndex,
      removedIndex: index,
      remainingCount: tracks.length,
    )!;
    final currentWasRemoved = index == currentIndex;
    await _replaceQueue(
      tracks,
      currentIndex: nextCurrentIndex,
      position: currentWasRemoved ? Duration.zero : _player.position,
      wasPlaying: _player.playing,
      activePlaylistSyncId: _activePlaylistSyncId,
    );
  }

  Future<void> _moveQueueItem(int fromIndex, int toIndex) async {
    if (fromIndex < 0 ||
        fromIndex >= _tracks.length ||
        toIndex < 0 ||
        toIndex >= _tracks.length) {
      throw RangeError('Queue position is out of range.');
    }
    if (fromIndex == toIndex) {
      return;
    }

    final tracks = [..._tracks];
    final moved = tracks.removeAt(fromIndex);
    tracks.insert(toIndex, moved);
    final currentIndex = _currentIndex;
    if (currentIndex == null) {
      throw StateError(
        'Cannot reorder a queue before playback is initialized.',
      );
    }
    final nextCurrentIndex = QueueIndexPolicy.afterMove(
      currentIndex: currentIndex,
      fromIndex: fromIndex,
      toIndex: toIndex,
    );
    await _replaceQueue(
      tracks,
      currentIndex: nextCurrentIndex,
      position: _player.position,
      wasPlaying: _player.playing,
      activePlaylistSyncId: _activePlaylistSyncId,
    );
  }

  Future<void> _replaceQueue(
    List<MusicTrack> tracks, {
    required int currentIndex,
    required Duration position,
    required bool wasPlaying,
    required String? activePlaylistSyncId,
  }) async {
    if (tracks.isEmpty || currentIndex < 0 || currentIndex >= tracks.length) {
      throw RangeError('Queue position is out of range.');
    }
    _tracks = List.unmodifiable(tracks);
    _currentIndex = null;
    _activePlaylistSyncId = activePlaylistSyncId;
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
      initialIndex: currentIndex,
      initialPosition: position,
    );
    _currentIndex = currentIndex;
    mediaItem.add(items[currentIndex]);
    await _persistQueue();
    if (wasPlaying) {
      await play();
    }
  }

  Future<void> _persistQueue() async {
    await (await _queueRepository).save(
      trackIds: _tracks.map((track) => track.id).toList(growable: false),
      currentIndex: _currentIndex,
      positionMs: _player.position.inMilliseconds,
      repeatMode: _repeatModeString(_player.loopMode),
      shuffleEnabled: _player.shuffleModeEnabled,
      activePlaylistSyncId: _activePlaylistSyncId,
    );
  }

  Future<void> _persistEmptyQueue() async {
    await (await _queueRepository).save(
      trackIds: const [],
      currentIndex: null,
      positionMs: 0,
      repeatMode: _repeatModeString(_player.loopMode),
      shuffleEnabled: _player.shuffleModeEnabled,
    );
  }

  void _persistQueuePosition() {
    if (_tracks.isEmpty || _currentIndex == null) {
      return;
    }
    unawaited(
      _queueRepository
          .then(
            (repository) => repository.savePosition(
              currentIndex: _currentIndex,
              positionMs: _player.position.inMilliseconds,
            ),
          )
          .catchError((Object error, StackTrace stackTrace) {
            if (error is DatabaseException) {
              customEvent.add(
                'Playback continues, but queue state was not saved.',
              );
              return;
            }
            Error.throwWithStackTrace(error, stackTrace);
          }),
    );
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
    _persistQueuePosition();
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
        repeatMode: _repeatModeFor(_player.loopMode),
        shuffleMode: _player.shuffleModeEnabled
            ? AudioServiceShuffleMode.all
            : AudioServiceShuffleMode.none,
      ),
    );
  }

  void _publishLoopMode(LoopMode mode) {
    playbackState.add(
      playbackState.value.copyWith(repeatMode: _repeatModeFor(mode)),
    );
  }

  void _publishShuffleMode(bool enabled) {
    playbackState.add(
      playbackState.value.copyWith(
        shuffleMode: enabled
            ? AudioServiceShuffleMode.all
            : AudioServiceShuffleMode.none,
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

  static LoopMode _loopModeFor(String mode) => switch (mode) {
    'one' => LoopMode.one,
    'all' => LoopMode.all,
    'none' => LoopMode.off,
    _ => throw FormatException('Unknown saved repeat mode: $mode'),
  };

  static String _repeatModeString(LoopMode mode) => switch (mode) {
    LoopMode.one => 'one',
    LoopMode.all => 'all',
    LoopMode.off => 'none',
  };

  static AudioServiceRepeatMode _repeatModeFor(LoopMode mode) => switch (mode) {
    LoopMode.one => AudioServiceRepeatMode.one,
    LoopMode.all => AudioServiceRepeatMode.all,
    LoopMode.off => AudioServiceRepeatMode.none,
  };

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
