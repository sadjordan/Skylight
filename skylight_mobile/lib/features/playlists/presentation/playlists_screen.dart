import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/shared/widgets/feature_not_ready_state.dart';

class PlaylistsScreen extends StatelessWidget {
  const PlaylistsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const FeatureNotReadyState(
      icon: Icons.playlist_play_outlined,
      title: 'Playlist management is coming later',
      description: 'Playlists will be available after the local library and playback foundations.',
    );
  }
}
