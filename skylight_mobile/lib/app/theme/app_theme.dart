import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/app/theme/app_colors.dart';

abstract final class AppTheme {
  static ThemeData light() {
    final colorScheme =
        ColorScheme.fromSeed(
          seedColor: AppColors.petrolGreen,
          brightness: Brightness.light,
        ).copyWith(
          primary: AppColors.petrolGreen,
          onPrimary: AppColors.warmIvory,
          secondary: AppColors.darkTurquoise,
          onSecondary: AppColors.warmIvory,
          tertiary: AppColors.vibrantTeal,
          onTertiary: AppColors.deepTeal,
          surface: AppColors.warmIvory,
          onSurface: AppColors.deepTeal,
          primaryContainer: AppColors.paleMint,
          onPrimaryContainer: AppColors.deepTeal,
          secondaryContainer: AppColors.paleMint,
          onSecondaryContainer: AppColors.deepTeal,
        );

    return _build(colorScheme);
  }

  static ThemeData dark() {
    final colorScheme =
        ColorScheme.fromSeed(
          seedColor: AppColors.vibrantTeal,
          brightness: Brightness.dark,
        ).copyWith(
          primary: AppColors.vibrantTeal,
          onPrimary: AppColors.deepTeal,
          secondary: AppColors.paleMint,
          onSecondary: AppColors.deepTeal,
          tertiary: AppColors.warmIvory,
          onTertiary: AppColors.deepTeal,
          surface: AppColors.deepTeal,
          onSurface: AppColors.warmIvory,
          primaryContainer: AppColors.petrolGreen,
          onPrimaryContainer: AppColors.warmIvory,
          secondaryContainer: AppColors.petrolGreen,
          onSecondaryContainer: AppColors.warmIvory,
        );

    return _build(colorScheme);
  }

  static ThemeData _build(ColorScheme colorScheme) {
    return ThemeData(
      colorScheme: colorScheme,
      useMaterial3: true,
      scaffoldBackgroundColor: colorScheme.surface,
      appBarTheme: AppBarTheme(
        backgroundColor: colorScheme.surface,
        foregroundColor: colorScheme.onSurface,
        centerTitle: false,
        elevation: 0,
      ),
      cardTheme: CardThemeData(
        color: colorScheme.secondaryContainer,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(48, 48),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
          ),
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: colorScheme.surface,
        indicatorColor: colorScheme.secondaryContainer,
        labelTextStyle: WidgetStatePropertyAll(
          TextStyle(color: colorScheme.onSurface),
        ),
      ),
    );
  }
}
