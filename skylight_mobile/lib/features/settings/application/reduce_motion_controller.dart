import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';

class ReduceMotionController extends AsyncNotifier<bool> {
  static const settingKey = 'reduce_motion_enabled';

  @override
  Future<bool> build() async {
    final value = await (await ref.watch(appDatabaseProvider.future))
        .readSetting(settingKey);
    return value == 'true';
  }

  Future<void> setEnabled(bool enabled) async {
    await (await ref.read(appDatabaseProvider.future)).writeSetting(
      settingKey,
      enabled ? 'true' : 'false',
    );
    state = AsyncData(enabled);
  }
}

final reduceMotionProvider =
    AsyncNotifierProvider<ReduceMotionController, bool>(
      ReduceMotionController.new,
    );
