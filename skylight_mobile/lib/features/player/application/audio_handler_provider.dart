import 'dart:async';

import 'package:audio_service/audio_service.dart';
import 'package:audio_session/audio_session.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:skylight_mobile/app/theme/app_colors.dart';
import 'package:skylight_mobile/core/providers/app_providers.dart';
import 'package:skylight_mobile/features/player/infrastructure/skylight_audio_handler.dart';

final audioHandlerProvider = FutureProvider<AudioHandler>((ref) async {
  final session = await AudioSession.instance;
  await session.configure(const AudioSessionConfiguration.music());
  final databaseFuture = ref.watch(appDatabaseProvider.future);

  final handler = await AudioService.init(
    builder: () => SkylightAudioHandler(database: databaseFuture),
    config: const AudioServiceConfig(
      androidNotificationChannelId: 'com.sadjordan.skylight_mobile.playback',
      androidNotificationChannelName: 'Skylight playback',
      androidNotificationChannelDescription:
          'Controls for local music playback',
      notificationColor: AppColors.deepTeal,
      androidNotificationOngoing: true,
      androidStopForegroundOnPause: true,
    ),
  );
  await handler.customAction('restoreQueue');

  final noisySubscription = session.becomingNoisyEventStream.listen((_) {
    unawaited(handler.pause());
  });
  ref.onDispose(() {
    unawaited(noisySubscription.cancel());
    unawaited(handler.customAction('dispose'));
  });

  return handler;
});

final playbackIssuesProvider = StreamProvider<String>((ref) async* {
  final handler = await ref.watch(audioHandlerProvider.future);
  yield* handler.customEvent
      .where((event) => event is String)
      .map((event) => event as String);
});
