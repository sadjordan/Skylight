import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:sqflite/sqflite.dart';

class QueueRepository {
  const QueueRepository(this._database);

  final Future<AppDatabase> _database;

  Future<void> save({
    required List<int> trackIds,
    required int? currentIndex,
    required int positionMs,
    required String repeatMode,
    required bool shuffleEnabled,
    String? activePlaylistSyncId,
  }) async {
    _validateState(trackIds, currentIndex, positionMs, repeatMode);
    final db = await (await _database).database;
    final now = DateTime.now().toUtc().toIso8601String();
    await db.transaction((transaction) async {
      await transaction.delete('queue_entries');
      final batch = transaction.batch();
      for (var index = 0; index < trackIds.length; index++) {
        batch.insert('queue_entries', {
          'track_id': trackIds[index],
          'position': index,
          'added_at': now,
        });
      }
      await batch.commit(noResult: true);
      await _writeSetting(transaction, 'queue_current_index', currentIndex);
      await _writeSetting(transaction, 'queue_position_ms', positionMs);
      await _writeSetting(transaction, 'queue_repeat_mode', repeatMode);
      await _writeSetting(
        transaction,
        'queue_shuffle_enabled',
        shuffleEnabled ? 'true' : 'false',
      );
      await _writeSetting(
        transaction,
        AppDatabase.activePlaybackPlaylistSetting,
        activePlaylistSyncId ?? '',
      );
    });
  }

  Future<void> savePosition({
    required int? currentIndex,
    required int positionMs,
  }) async {
    if (positionMs < 0) {
      throw ArgumentError.value(positionMs, 'positionMs');
    }
    final db = await (await _database).database;
    final count = Sqflite.firstIntValue(
      await db.rawQuery('SELECT COUNT(*) FROM queue_entries'),
    )!;
    if (count == 0 && currentIndex != null ||
        count > 0 &&
            (currentIndex == null ||
                currentIndex < 0 ||
                currentIndex >= count)) {
      throw RangeError('Saved queue index is out of range.');
    }
    await db.transaction((transaction) async {
      await _writeSetting(transaction, 'queue_current_index', currentIndex);
      await _writeSetting(transaction, 'queue_position_ms', positionMs);
    });
  }

  Future<void> saveModes({
    required String repeatMode,
    required bool shuffleEnabled,
  }) async {
    _validateRepeatMode(repeatMode);
    final db = await (await _database).database;
    await db.transaction((transaction) async {
      await _writeSetting(transaction, 'queue_repeat_mode', repeatMode);
      await _writeSetting(
        transaction,
        'queue_shuffle_enabled',
        shuffleEnabled ? 'true' : 'false',
      );
    });
  }

  Future<SavedQueueState> load() async {
    final db = await (await _database).database;
    final entries = await db.query('queue_entries', orderBy: 'position');
    final settings = await db.query(
      'app_settings',
      columns: ['key', 'value'],
      where: 'key IN (?, ?, ?, ?, ?)',
      whereArgs: [
        'queue_current_index',
        'queue_position_ms',
        'queue_repeat_mode',
        'queue_shuffle_enabled',
        AppDatabase.activePlaybackPlaylistSetting,
      ],
    );
    final values = {
      for (final setting in settings)
        setting['key']! as String: setting['value']! as String,
    };
    final trackIds = entries
        .map((entry) => entry['track_id']! as int)
        .toList(growable: false);
    final currentIndex = _readInt(values, 'queue_current_index');
    final positionMs = _readInt(values, 'queue_position_ms') ?? 0;
    final repeatMode = values['queue_repeat_mode'] ?? 'none';
    _validateRepeatMode(repeatMode);
    if (positionMs < 0) {
      throw const FormatException(
        'Saved playback position cannot be negative.',
      );
    }
    if (trackIds.isEmpty && currentIndex != null ||
        trackIds.isNotEmpty &&
            (currentIndex == null ||
                currentIndex < 0 ||
                currentIndex >= trackIds.length)) {
      throw const FormatException('Saved queue index is invalid.');
    }

    final shuffleValue = values['queue_shuffle_enabled'] ?? 'false';
    if (shuffleValue != 'true' && shuffleValue != 'false') {
      throw FormatException('Unknown saved shuffle state: $shuffleValue');
    }
    return SavedQueueState(
      trackIds: trackIds,
      currentIndex: currentIndex,
      positionMs: positionMs,
      repeatMode: repeatMode,
      shuffleEnabled: shuffleValue == 'true',
      activePlaylistSyncId:
          values[AppDatabase.activePlaybackPlaylistSetting] == ''
          ? null
          : values[AppDatabase.activePlaybackPlaylistSetting],
    );
  }

  Future<void> _writeSetting(
    DatabaseExecutor transaction,
    String key,
    Object? value,
  ) async {
    await transaction.insert('app_settings', {
      'key': key,
      'value': value?.toString() ?? '',
      'updated_at': DateTime.now().toUtc().toIso8601String(),
    }, conflictAlgorithm: ConflictAlgorithm.replace);
  }

  static int? _readInt(Map<String, String> values, String key) {
    final value = values[key];
    if (value == null || value.isEmpty) {
      return null;
    }
    final parsed = int.tryParse(value);
    if (parsed == null) {
      throw FormatException('Invalid saved integer for $key: $value');
    }
    return parsed;
  }

  static void _validateState(
    List<int> trackIds,
    int? currentIndex,
    int positionMs,
    String repeatMode,
  ) {
    if (positionMs < 0) {
      throw ArgumentError.value(positionMs, 'positionMs');
    }
    if (trackIds.isEmpty && currentIndex != null ||
        trackIds.isNotEmpty &&
            (currentIndex == null ||
                currentIndex < 0 ||
                currentIndex >= trackIds.length)) {
      throw RangeError('Queue index is out of range.');
    }
    _validateRepeatMode(repeatMode);
  }

  static void _validateRepeatMode(String mode) {
    if (mode != 'none' && mode != 'all' && mode != 'one') {
      throw ArgumentError.value(mode, 'repeatMode');
    }
  }
}

class SavedQueueState {
  const SavedQueueState({
    required this.trackIds,
    required this.currentIndex,
    required this.positionMs,
    required this.repeatMode,
    required this.shuffleEnabled,
    required this.activePlaylistSyncId,
  });

  final List<int> trackIds;
  final int? currentIndex;
  final int positionMs;
  final String repeatMode;
  final bool shuffleEnabled;
  final String? activePlaylistSyncId;
}
