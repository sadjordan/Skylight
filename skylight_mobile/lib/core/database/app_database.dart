import 'package:path/path.dart' as path;
import 'package:sqflite/sqflite.dart';

class AppDatabase {
  AppDatabase({required DatabaseFactory factory, required String databasePath})
    : _factory = factory,
      _databasePath = databasePath;

  static const schemaVersion = 2;
  static const filename = 'skylight_mobile.db';
  static const selectedEditingPlaylistSetting =
      'selected_playlist_for_editing_sync_id';
  static const activePlaybackPlaylistSetting =
      'active_playback_playlist_sync_id';
  static const lyricsAutoFetchSetting = 'lyrics_auto_fetch_enabled';

  final DatabaseFactory _factory;
  final String _databasePath;
  Database? _instance;

  static Future<AppDatabase> openDefault() async {
    final appDatabase = AppDatabase(
      factory: databaseFactory,
      databasePath: path.join(await getDatabasesPath(), filename),
    );
    await appDatabase.database;
    return appDatabase;
  }

  Future<Database> get database async {
    return _instance ??= await _factory.openDatabase(
      _databasePath,
      options: OpenDatabaseOptions(
        version: schemaVersion,
        onConfigure: (database) async {
          await database.execute('PRAGMA foreign_keys = ON');
        },
        onCreate: _onCreate,
        onUpgrade: _upgrade,
      ),
    );
  }

  Future<String?> readSetting(String key) async {
    final rows = await (await database).query(
      'app_settings',
      columns: ['value'],
      where: 'key = ?',
      whereArgs: [key],
      limit: 1,
    );
    return rows.isEmpty ? null : rows.single['value'] as String;
  }

  Future<void> writeSetting(String key, String value) async {
    final db = await database;
    await db.transaction((transaction) async {
      await transaction.insert('app_settings', {
        'key': key,
        'value': value,
        'updated_at': DateTime.now().toUtc().toIso8601String(),
      }, conflictAlgorithm: ConflictAlgorithm.replace);
    });
  }

  Future<String> getOrCreateSetting(
    String key,
    String Function() createValue,
  ) async {
    final db = await database;
    return db.transaction((transaction) async {
      final rows = await transaction.query(
        'app_settings',
        columns: ['value'],
        where: 'key = ?',
        whereArgs: [key],
        limit: 1,
      );
      if (rows.isNotEmpty) {
        return rows.single['value'] as String;
      }

      final value = createValue();
      await transaction.insert('app_settings', {
        'key': key,
        'value': value,
        'updated_at': DateTime.now().toUtc().toIso8601String(),
      });
      return value;
    });
  }

  Future<bool> insertListeningEvent(Map<String, Object?> event) async {
    final insertedId = await (await database).insert(
      'listening_events',
      event,
      conflictAlgorithm: ConflictAlgorithm.ignore,
    );
    return insertedId != 0;
  }

  Future<void> close() async {
    final db = _instance;
    _instance = null;
    if (db != null) {
      await db.close();
    }
  }

  Future<void> _onCreate(Database database, int version) async {
    await _createV1(database, 1);
    if (version >= 2) {
      await _createV2(database);
    }
  }

  Future<void> _upgrade(
    Database database,
    int oldVersion,
    int newVersion,
  ) async {
    for (var version = oldVersion + 1; version <= newVersion; version++) {
      switch (version) {
        case 1:
          await _createV1(database, version);
        case 2:
          await _createV2(database);
        default:
          throw StateError(
            'No database migration exists for version $version.',
          );
      }
    }
  }

  Future<void> _createV2(Database database) async {
    await database.execute('''
      CREATE TABLE track_lyrics (
        track_id INTEGER PRIMARY KEY,
        plain_lyrics TEXT,
        source TEXT,
        status TEXT NOT NULL
          CHECK (status IN ('found', 'not_found', 'error')),
        fetched_at TEXT NOT NULL,
        FOREIGN KEY (track_id) REFERENCES tracks(id) ON DELETE CASCADE
      )
    ''');
  }

  Future<void> _createV1(Database database, int version) async {
    await database.execute('''
      CREATE TABLE artists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sync_id TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        normalized_name TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
      )
    ''');
    await database.execute('''
      CREATE TABLE albums (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sync_id TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL,
        normalized_title TEXT NOT NULL,
        artist_id INTEGER,
        release_year INTEGER,
        artwork_uri TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (artist_id) REFERENCES artists(id) ON DELETE SET NULL
      )
    ''');
    await database.execute('''
      CREATE TABLE tracks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sync_id TEXT NOT NULL UNIQUE,
        storage_key TEXT NOT NULL UNIQUE,
        content_sha256 TEXT,
        title TEXT NOT NULL,
        normalized_title TEXT NOT NULL,
        artist_id INTEGER,
        album_id INTEGER,
        file_status TEXT NOT NULL DEFAULT 'available'
          CHECK (file_status IN ('available', 'missing', 'permission_required')),
        duration_ms INTEGER CHECK (duration_ms IS NULL OR duration_ms >= 0),
        track_number INTEGER CHECK (track_number IS NULL OR track_number > 0),
        disc_number INTEGER CHECK (disc_number IS NULL OR disc_number > 0),
        source_provider TEXT,
        source_url TEXT,
        imported_at TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        deleted_at TEXT,
        FOREIGN KEY (artist_id) REFERENCES artists(id) ON DELETE SET NULL,
        FOREIGN KEY (album_id) REFERENCES albums(id) ON DELETE SET NULL
      )
    ''');
    await database.execute('''
      CREATE TABLE playlists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sync_id TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        normalized_name TEXT NOT NULL UNIQUE,
        description TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        deleted_at TEXT
      )
    ''');
    await database.execute('''
      CREATE TABLE playlist_tracks (
        playlist_id INTEGER NOT NULL,
        track_id INTEGER NOT NULL,
        position INTEGER NOT NULL CHECK (position >= 0),
        added_at TEXT NOT NULL,
        PRIMARY KEY (playlist_id, track_id),
        UNIQUE (playlist_id, position),
        FOREIGN KEY (playlist_id) REFERENCES playlists(id) ON DELETE CASCADE,
        FOREIGN KEY (track_id) REFERENCES tracks(id) ON DELETE CASCADE
      )
    ''');
    await database.execute('''
      CREATE TABLE queue_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        track_id INTEGER NOT NULL,
        position INTEGER NOT NULL CHECK (position >= 0) UNIQUE,
        added_at TEXT NOT NULL,
        FOREIGN KEY (track_id) REFERENCES tracks(id) ON DELETE CASCADE
      )
    ''');
    await database.execute('''
      CREATE TABLE app_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TEXT NOT NULL
      )
    ''');
    await database.execute('''
      CREATE TABLE listening_events (
        event_id TEXT PRIMARY KEY,
        track_sync_id TEXT NOT NULL,
        track_id INTEGER,
        title_snapshot TEXT NOT NULL,
        artist_snapshot TEXT,
        event_type TEXT NOT NULL,
        occurred_at TEXT NOT NULL,
        origin_device_id TEXT,
        FOREIGN KEY (track_id) REFERENCES tracks(id) ON DELETE SET NULL
      )
    ''');
    await database.execute(
      'CREATE INDEX idx_tracks_normalized_title ON tracks(normalized_title)',
    );
    await database.execute(
      'CREATE UNIQUE INDEX idx_tracks_content_sha256 ON tracks(content_sha256) WHERE content_sha256 IS NOT NULL',
    );
    await database.execute(
      'CREATE UNIQUE INDEX idx_albums_artist_title ON albums(COALESCE(artist_id, -1), normalized_title)',
    );
    await database.execute(
      'CREATE INDEX idx_tracks_artist_id ON tracks(artist_id)',
    );
    await database.execute(
      'CREATE INDEX idx_tracks_album_order ON tracks(album_id, disc_number, track_number)',
    );
    await database.execute(
      'CREATE INDEX idx_playlist_tracks_order ON playlist_tracks(playlist_id, position)',
    );
    await database.execute(
      'CREATE INDEX idx_listening_events_track_time ON listening_events(track_sync_id, occurred_at)',
    );
    await database.execute(
      'CREATE INDEX idx_listening_events_time ON listening_events(occurred_at)',
    );
  }
}
