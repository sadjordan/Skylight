import 'package:flutter_test/flutter_test.dart';
import 'package:skylight_mobile/features/queue/domain/queue_index_policy.dart';

void main() {
  test('tracks current item when another item moves across it', () {
    expect(
      QueueIndexPolicy.afterMove(currentIndex: 2, fromIndex: 0, toIndex: 3),
      1,
    );
    expect(
      QueueIndexPolicy.afterMove(currentIndex: 1, fromIndex: 3, toIndex: 0),
      2,
    );
  });

  test('selects a valid next item when current item is removed', () {
    expect(
      QueueIndexPolicy.afterRemove(
        currentIndex: 1,
        removedIndex: 1,
        remainingCount: 2,
      ),
      1,
    );
    expect(
      QueueIndexPolicy.afterRemove(
        currentIndex: 0,
        removedIndex: 0,
        remainingCount: 0,
      ),
      isNull,
    );
  });
}
