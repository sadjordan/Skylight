class ListeningEvent {
  const ListeningEvent({
    required this.eventId,
    required this.trackSyncId,
    required this.titleSnapshot,
    required this.eventType,
    required this.occurredAt,
    this.trackId,
    this.artistSnapshot,
    this.originDeviceId,
  });

  final String eventId;
  final String trackSyncId;
  final int? trackId;
  final String titleSnapshot;
  final String? artistSnapshot;
  final String eventType;
  final String occurredAt;
  final String? originDeviceId;
}
