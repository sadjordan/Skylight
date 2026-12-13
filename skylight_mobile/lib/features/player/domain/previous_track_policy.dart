class PreviousTrackPolicy {
  const PreviousTrackPolicy({
    this.restartThreshold = const Duration(seconds: 3),
  });

  final Duration restartThreshold;

  bool shouldRestartCurrent({
    required Duration position,
    required bool hasPrevious,
  }) {
    return !hasPrevious || position >= restartThreshold;
  }
}
