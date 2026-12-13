abstract final class QueueIndexPolicy {
  static int afterMove({
    required int currentIndex,
    required int fromIndex,
    required int toIndex,
  }) {
    if (currentIndex == fromIndex) {
      return toIndex;
    }
    if (fromIndex < currentIndex && toIndex >= currentIndex) {
      return currentIndex - 1;
    }
    if (fromIndex > currentIndex && toIndex <= currentIndex) {
      return currentIndex + 1;
    }
    return currentIndex;
  }

  static int? afterRemove({
    required int? currentIndex,
    required int removedIndex,
    required int remainingCount,
  }) {
    if (remainingCount == 0) {
      return null;
    }
    if (currentIndex == null) {
      return 0;
    }
    if (removedIndex < currentIndex) {
      return currentIndex - 1;
    }
    if (removedIndex == currentIndex) {
      return currentIndex.clamp(0, remainingCount - 1);
    }
    return currentIndex;
  }
}
