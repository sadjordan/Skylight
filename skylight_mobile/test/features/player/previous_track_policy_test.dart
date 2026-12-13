import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/features/player/domain/previous_track_policy.dart';

void main() {
  const policy = PreviousTrackPolicy();

  test('restarts current track after the three-second threshold', () {
    expect(
      policy.shouldRestartCurrent(
        position: const Duration(seconds: 4),
        hasPrevious: true,
      ),
      isTrue,
    );
  });

  test('goes to previous track before threshold when one exists', () {
    expect(
      policy.shouldRestartCurrent(
        position: const Duration(seconds: 2),
        hasPrevious: true,
      ),
      isFalse,
    );
  });

  test('restarts when there is no previous queue item', () {
    expect(
      policy.shouldRestartCurrent(
        position: const Duration(seconds: 1),
        hasPrevious: false,
      ),
      isTrue,
    );
  });
}
