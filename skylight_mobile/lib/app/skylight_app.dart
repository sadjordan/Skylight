import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:skylight_mobile/app/navigation/main_navigation.dart';
import 'package:skylight_mobile/app/theme/app_theme.dart';
import 'package:skylight_mobile/features/settings/application/reduce_motion_controller.dart';
import 'package:skylight_mobile/features/settings/application/theme_mode_controller.dart';

class SkylightApp extends ConsumerWidget {
  const SkylightApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final themeModeState = ref.watch(themeModeProvider);
    final themeMode = themeModeState.asData?.value ?? ThemeMode.system;
    final reduceMotion =
        ref.watch(reduceMotionProvider).asData?.value ?? false;

    final lightTheme = reduceMotion
        ? _withoutEffects(AppTheme.light())
        : AppTheme.light();
    final darkTheme = reduceMotion
        ? _withoutEffects(AppTheme.dark())
        : AppTheme.dark();

    return MaterialApp(
      title: 'Skylight',
      theme: lightTheme,
      darkTheme: darkTheme,
      themeMode: themeMode,
      builder: (context, child) {
        if (!reduceMotion || child == null) {
          return child ?? const SizedBox.shrink();
        }
        return MediaQuery(
          data: MediaQuery.of(context).copyWith(disableAnimations: true),
          child: child,
        );
      },
      home: themeModeState.when(
        data: (_) => const MainNavigation(),
        loading: () => const _StartupScreen(),
        error: (_, _) => _StartupErrorScreen(
          onRetry: () => ref.invalidate(themeModeProvider),
        ),
      ),
    );
  }

  static ThemeData _withoutEffects(ThemeData base) {
    return base.copyWith(
      splashFactory: NoSplash.splashFactory,
      highlightColor: Colors.transparent,
      pageTransitionsTheme: const PageTransitionsTheme(
        builders: {
          TargetPlatform.android: _NoTransitionsBuilder(),
          TargetPlatform.iOS: _NoTransitionsBuilder(),
        },
      ),
    );
  }
}

class _NoTransitionsBuilder extends PageTransitionsBuilder {
  const _NoTransitionsBuilder();

  @override
  Widget buildTransitions<T>(
    PageRoute<T> route,
    BuildContext context,
    Animation<double> animation,
    Animation<double> secondaryAnimation,
    Widget child,
  ) {
    return child;
  }
}

class _StartupScreen extends StatelessWidget {
  const _StartupScreen();

  @override
  Widget build(BuildContext context) {
    return const Scaffold(body: Center(child: CircularProgressIndicator()));
  }
}

class _StartupErrorScreen extends StatelessWidget {
  const _StartupErrorScreen({required this.onRetry});

  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.error_outline, size: 40),
              const SizedBox(height: 16),
              Text(
                'Skylight could not load its settings.',
                style: Theme.of(context).textTheme.titleMedium,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 16),
              FilledButton(onPressed: onRetry, child: const Text('Try again')),
            ],
          ),
        ),
      ),
    );
  }
}
