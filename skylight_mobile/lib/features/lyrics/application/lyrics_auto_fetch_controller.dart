import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:skylight_mobile/core/database/app_database.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';

class LyricsAutoFetchController extends AsyncNotifier<bool> {
  @override
  Future<bool> build() async {
    final value = await (await ref.watch(appDatabaseProvider.future))
        .readSetting(AppDatabase.lyricsAutoFetchSetting);
    return value == 'true';
  }

  Future<void> setEnabled(bool enabled) async {
    await (await ref.read(appDatabaseProvider.future)).writeSetting(
      AppDatabase.lyricsAutoFetchSetting,
      enabled ? 'true' : 'false',
    );
    state = AsyncData(enabled);
  }
}

final lyricsAutoFetchProvider =
    AsyncNotifierProvider<LyricsAutoFetchController, bool>(
      LyricsAutoFetchController.new,
    );
