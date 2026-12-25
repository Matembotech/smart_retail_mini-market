import 'package:material_ui/material_ui.dart';

/// Typography tokens mirrored from the Stitch theme.
///
/// Fonts are bundled in `assets/fonts/` so the POS remains fully usable offline.
abstract final class AppTypography {
  static const String displayFamily = 'RedHatDisplay';
  static const String bodyFamily = 'InstrumentSans';
  static const String monoFamily = 'RedHatMono';

  static const TextStyle displayLarge = TextStyle(
    fontFamily: displayFamily,
    fontSize: 36,
    height: 42 / 36,
    letterSpacing: -0.5,
    fontWeight: FontWeight.w700,
  );

  static const TextStyle displayLargeMobile = TextStyle(
    fontFamily: displayFamily,
    fontSize: 28,
    height: 34 / 28,
    letterSpacing: -0.25,
    fontWeight: FontWeight.w700,
  );

  static const TextStyle headlineLarge = TextStyle(
    fontFamily: displayFamily,
    fontSize: 24,
    height: 30 / 24,
    letterSpacing: -0.25,
    fontWeight: FontWeight.w700,
  );

  static const TextStyle headlineMedium = TextStyle(
    fontFamily: displayFamily,
    fontSize: 20,
    height: 26 / 20,
    letterSpacing: -0.1,
    fontWeight: FontWeight.w600,
  );

  static const TextStyle titleLarge = TextStyle(
    fontFamily: bodyFamily,
    fontSize: 18,
    height: 24 / 18,
    fontWeight: FontWeight.w600,
  );

  static const TextStyle titleMedium = TextStyle(
    fontFamily: bodyFamily,
    fontSize: 16,
    height: 22 / 16,
    fontWeight: FontWeight.w600,
  );

  static const TextStyle bodyLarge = TextStyle(
    fontFamily: bodyFamily,
    fontSize: 15,
    height: 22 / 15,
    fontWeight: FontWeight.w400,
  );

  static const TextStyle bodyMedium = TextStyle(
    fontFamily: bodyFamily,
    fontSize: 14,
    height: 20 / 14,
    fontWeight: FontWeight.w400,
  );

  static const TextStyle labelLarge = TextStyle(
    fontFamily: bodyFamily,
    fontSize: 14,
    height: 18 / 14,
    letterSpacing: 0.1,
    fontWeight: FontWeight.w600,
  );

  static const TextStyle labelMedium = TextStyle(
    fontFamily: bodyFamily,
    fontSize: 12,
    height: 16 / 12,
    letterSpacing: 0.2,
    fontWeight: FontWeight.w600,
  );

  static const TextStyle labelSmall = TextStyle(
    fontFamily: bodyFamily,
    fontSize: 12,
    height: 14 / 12,
    letterSpacing: 0.3,
    fontWeight: FontWeight.w600,
  );

  static const TextStyle monoMedium = TextStyle(
    fontFamily: monoFamily,
    fontSize: 14,
    height: 20 / 14,
    fontWeight: FontWeight.w500,
  );

  static const TextStyle monoSmall = TextStyle(
    fontFamily: monoFamily,
    fontSize: 12,
    height: 16 / 12,
    fontWeight: FontWeight.w500,
  );

  static TextTheme textTheme() {
    return const TextTheme(
      displayLarge: displayLarge,
      displayMedium: displayLargeMobile,
      displaySmall: headlineLarge,
      headlineLarge: headlineLarge,
      headlineMedium: headlineMedium,
      headlineSmall: titleLarge,
      titleLarge: titleLarge,
      titleMedium: titleMedium,
      titleSmall: labelLarge,
      bodyLarge: bodyLarge,
      bodyMedium: bodyMedium,
      bodySmall: bodyMedium,
      labelLarge: labelLarge,
      labelMedium: labelMedium,
      labelSmall: labelSmall,
    );
  }
}
