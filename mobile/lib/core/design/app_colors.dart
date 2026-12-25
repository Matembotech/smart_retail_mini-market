import 'package:material_ui/material_ui.dart';

/// Design tokens mirrored from the Stitch project "Smart Retail Flutter POS".
///
/// Colours are grouped by semantic role and light/dark scheme so widgets can
/// consume them through [ColorScheme], [AppSemanticColors] or directly here.
abstract final class AppColors {
  // Semantic / shared
  static const Color success = Color(0xFF16A34A);
  static const Color onSuccess = Color(0xFF060606);
  static const Color successContainer = Color(0xFFDCFCE7);
  static const Color onSuccessContainer = Color(0xFF14532D);
  static const Color warning = Color(0xFFC2410C);
  static const Color onWarning = Color(0xFFFFFFFF);
  static const Color warningContainer = Color(0xFFFFEDD5);
  static const Color onWarningContainer = Color(0xFF7C2D12);
  static const Color accentOrange = Color(0xFFF97316);
  static const Color onAccentOrange = Color(0xFF060606);

  // Light scheme
  static const Color lightPrimary = Color(0xFF0B2D5B);
  static const Color lightOnPrimary = Color(0xFFFFFFFF);
  static const Color lightPrimaryContainer = Color(0xFF123B73);
  static const Color lightOnPrimaryContainer = Color(0xFFDBEAFE);
  static const Color lightSecondary = Color(0xFF14B8A6);
  static const Color lightOnSecondary = Color(0xFF060606);
  static const Color lightSecondaryContainer = Color(0xFFCCFBF1);
  static const Color lightOnSecondaryContainer = Color(0xFF134E4A);
  static const Color lightTertiary = Color(0xFFF97316);
  static const Color lightOnTertiary = Color(0xFF060606);
  static const Color lightTertiaryContainer = Color(0xFFFFEDD5);
  static const Color lightOnTertiaryContainer = Color(0xFF7C2D12);
  static const Color lightError = Color(0xFFDC2626);
  static const Color lightOnError = Color(0xFFFFFFFF);
  static const Color lightErrorContainer = Color(0xFFFEE2E2);
  static const Color lightOnErrorContainer = Color(0xFF7F1D1D);
  static const Color lightBackground = Color(0xFFF8FAFC);
  static const Color lightOnBackground = Color(0xFF0F172A);
  static const Color lightSurface = Color(0xFFF8FAFC);
  static const Color lightSurfaceDim = Color(0xFFE2E8F0);
  static const Color lightSurfaceBright = Color(0xFFFFFFFF);
  static const Color lightSurfaceContainerLowest = Color(0xFFFFFFFF);
  static const Color lightSurfaceContainerLow = Color(0xFFF1F5F9);
  static const Color lightSurfaceContainer = Color(0xFFE2E8F0);
  static const Color lightSurfaceContainerHigh = Color(0xFFCBD5E1);
  static const Color lightSurfaceContainerHighest = Color(0xFF94A3B8);
  static const Color lightOnSurface = Color(0xFF0F172A);
  static const Color lightSurfaceVariant = Color(0xFFE2E8F0);
  static const Color lightOnSurfaceVariant = Color(0xFF475569);
  static const Color lightOutline = Color(0xFF64748B);
  static const Color lightOutlineVariant = Color(0xFFCBD5E1);
  static const Color lightInverseSurface = Color(0xFF1E293B);
  static const Color lightInverseOnSurface = Color(0xFFF8FAFC);
  static const Color lightInversePrimary = Color(0xFF93C5FD);

  // Dark scheme
  static const Color darkPrimary = Color(0xFFB4C6F2);
  static const Color darkOnPrimary = Color(0xFF041B3D);
  static const Color darkPrimaryContainer = Color(0xFF1D3053);
  static const Color darkOnPrimaryContainer = Color(0xFFD8E2FF);
  static const Color darkSecondary = Color(0xFF81D4D8);
  static const Color darkOnSecondary = Color(0xFF002021);
  static const Color darkSecondaryContainer = Color(0xFF004F52);
  static const Color darkOnSecondaryContainer = Color(0xFF9DF0F4);
  static const Color darkTertiary = Color(0xFFFFB690);
  static const Color darkOnTertiary = Color(0xFF341100);
  static const Color darkTertiaryContainer = Color(0xFF552100);
  static const Color darkOnTertiaryContainer = Color(0xFFFFDBCB);
  static const Color darkError = Color(0xFFFFB4AB);
  static const Color darkOnError = Color(0xFF410002);
  static const Color darkErrorContainer = Color(0xFF93000A);
  static const Color darkOnErrorContainer = Color(0xFFFFDAD6);
  static const Color darkBackground = Color(0xFF121316);
  static const Color darkOnBackground = Color(0xFFE4E2E5);
  static const Color darkSurface = Color(0xFF121316);
  static const Color darkSurfaceDim = Color(0xFF121316);
  static const Color darkSurfaceBright = Color(0xFF39393C);
  static const Color darkSurfaceContainerLowest = Color(0xFF0D0E11);
  static const Color darkSurfaceContainerLow = Color(0xFF1B1B1E);
  static const Color darkSurfaceContainer = Color(0xFF1F2024);
  static const Color darkSurfaceContainerHigh = Color(0xFF292A2E);
  static const Color darkSurfaceContainerHighest = Color(0xFF34353A);
  static const Color darkOnSurface = Color(0xFFE4E2E5);
  static const Color darkSurfaceVariant = Color(0xFF44474E);
  static const Color darkOnSurfaceVariant = Color(0xFFC5C6CF);
  static const Color darkOutline = Color(0xFF8F9099);
  static const Color darkOutlineVariant = Color(0xFF44474E);
  static const Color darkInverseSurface = Color(0xFFE4E2E5);
  static const Color darkInverseOnSurface = Color(0xFF303033);
  static const Color darkInversePrimary = Color(0xFF4C5E84);
}
