/// Spacing scale from the Stitch theme (gutter-*, section, page-margin).
abstract final class AppSpacing {
  static const double xs = 4;
  static const double sm = 8;
  static const double md = 12;
  static const double lg = 16;
  static const double xl = 24;
  static const double section = 24;
  static const double pageMargin = 16;
}

/// Corner radii from the Stitch theme (`borderRadius`).
abstract final class AppRadius {
  static const double sm = 6;
  static const double base = 8;
  static const double md = 12;
  static const double lg = 16;
  static const double xl = 20;
  static const double full = 9999;
}

/// Motion durations from the Stitch theme (`transitionDuration`).
abstract final class AppDurations {
  static const Duration stateChange = Duration(milliseconds: 100);
  static const Duration surfaceEnter = Duration(milliseconds: 220);
  static const Duration surfaceExit = Duration(milliseconds: 150);

  /// Minimum time the branded splash stays on screen during a cold start.
  ///
  /// Kept short so startup feels responsive; override for design review or QA
  /// with `--dart-define=SPLASH_HOLD_MS=1800`.
  static const Duration splashHold = Duration(
    milliseconds: int.fromEnvironment('SPLASH_HOLD_MS', defaultValue: 900),
  );
}
