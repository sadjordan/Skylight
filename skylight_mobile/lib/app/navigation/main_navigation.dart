import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:skylight_mobile/features/library/presentation/library_screen.dart';
import 'package:skylight_mobile/features/playlists/presentation/playlists_screen.dart';
import 'package:skylight_mobile/features/player/application/audio_handler_provider.dart';
import 'package:skylight_mobile/features/player/presentation/mini_player.dart';
import 'package:skylight_mobile/features/queue/presentation/queue_screen.dart';
import 'package:skylight_mobile/features/settings/application/reduce_motion_controller.dart';
import 'package:skylight_mobile/features/settings/presentation/settings_screen.dart';

class MainNavigation extends ConsumerStatefulWidget {
  const MainNavigation({super.key});

  @override
  ConsumerState<MainNavigation> createState() => _MainNavigationState();
}

class _MainNavigationState extends ConsumerState<MainNavigation> {
  static const _pages = [
    LibraryScreen(),
    QueueScreen(),
    PlaylistsScreen(),
    SettingsScreen(),
  ];

  static const _destinations = [
    NavigationDestination(
      icon: Icon(Icons.library_music_outlined),
      selectedIcon: Icon(Icons.library_music),
      label: 'Library',
    ),
    NavigationDestination(
      icon: Icon(Icons.queue_music_outlined),
      selectedIcon: Icon(Icons.queue_music),
      label: 'Queue',
    ),
    NavigationDestination(
      icon: Icon(Icons.playlist_play_outlined),
      selectedIcon: Icon(Icons.playlist_play),
      label: 'Playlists',
    ),
    NavigationDestination(
      icon: Icon(Icons.settings_outlined),
      selectedIcon: Icon(Icons.settings),
      label: 'Settings',
    ),
  ];

  int _selectedIndex = 0;

  @override
  Widget build(BuildContext context) {
    ref.listen(playbackIssuesProvider, (previous, next) {
      next.whenData((message) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(message)));
      });
    });

    final reduceMotion =
        ref.watch(reduceMotionProvider).asData?.value ?? false;

    return Scaffold(
      appBar: AppBar(title: Text(_destinations[_selectedIndex].label)),
      body: reduceMotion
          ? _pages[_selectedIndex]
          : IndexedStack(index: _selectedIndex, children: _pages),
      bottomNavigationBar: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const MiniPlayer(),
          NavigationBar(
            selectedIndex: _selectedIndex,
            destinations: _destinations,
            onDestinationSelected: (index) {
              setState(() => _selectedIndex = index);
            },
          ),
        ],
      ),
    );
  }
}
