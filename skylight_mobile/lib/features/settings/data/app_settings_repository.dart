import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/core/database/app_database.dart';

class AppSettingsRepository {
  const AppSettingsRepository(this._database);

  final Future<AppDatabase> _database;

  Future<ThemeMode> getThemeMode() async {
    final storedValue = await (await _database).readSetting('theme_mode');
    if (storedValue == null) {
      return ThemeMode.system;
    }

    return switch (storedValue) {
      'system' => ThemeMode.system,
      'light' => ThemeMode.light,
      'dark' => ThemeMode.dark,
      _ => throw FormatException('Unknown saved theme mode: $storedValue'),
    };
  }

  Future<void> setThemeMode(ThemeMode mode) async {
    await (await _database).writeSetting('theme_mode', mode.name);
  }
}
