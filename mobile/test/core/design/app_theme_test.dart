import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:smart_retail_pos/core/design/app_colors.dart';
import 'package:smart_retail_pos/core/design/app_semantic_colors.dart';
import 'package:smart_retail_pos/core/design/app_spacing.dart';
import 'package:smart_retail_pos/core/design/app_theme.dart';
import 'package:smart_retail_pos/core/design/app_typography.dart';

void main() {
  group('Design tokens', () {
    test('core palette matches the Stitch theme', () {
      expect(AppColors.lightPrimary, const Color(0xFF0B2D5B));
      expect(AppColors.lightSecondary, const Color(0xFF14B8A6));
      expect(AppColors.lightTertiary, const Color(0xFFF97316));
      expect(AppColors.success, const Color(0xFF16A34A));
      expect(AppColors.warning, const Color(0xFFC2410C));
      expect(AppColors.lightError, const Color(0xFFDC2626));
      expect(AppColors.lightSurface, const Color(0xFFF8FAFC));
      expect(AppColors.darkSurface, const Color(0xFF121316));
      expect(AppColors.darkPrimary, const Color(0xFFB4C6F2));
    });

    test('spacing and radius scale match the Stitch theme', () {
      expect(AppSpacing.xs, 4);
      expect(AppSpacing.pageMargin, 16);
      expect(AppSpacing.section, 24);
      expect(AppRadius.sm, 6);
      expect(AppRadius.base, 8);
      expect(AppRadius.md, 12);
      expect(AppRadius.lg, 16);
      expect(AppRadius.xl, 20);
    });

    test('typography uses the bundled font families', () {
      final theme = AppTypography.textTheme();

      expect(AppTypography.displayFamily, 'RedHatDisplay');
      expect(AppTypography.bodyFamily, 'InstrumentSans');
      expect(AppTypography.monoFamily, 'RedHatMono');
      expect(theme.displayLarge?.fontSize, 36);
      expect(theme.displayLarge?.fontFamily, 'RedHatDisplay');
      expect(theme.headlineMedium?.fontSize, 20);
      expect(theme.bodyMedium?.fontSize, 14);
      expect(theme.labelLarge?.fontWeight, FontWeight.w600);
      expect(AppTypography.monoMedium.fontFamily, 'RedHatMono');
    });
  });

  group('AppTheme', () {
    test(
      'light theme exposes the light colour scheme and semantic palette',
      () {
        final theme = AppTheme.light();

        expect(theme.brightness, Brightness.light);
        expect(theme.colorScheme.primary, AppColors.lightPrimary);
        expect(theme.colorScheme.secondary, AppColors.lightSecondary);
        expect(theme.colorScheme.surface, AppColors.lightSurface);
        expect(theme.colorScheme.outlineVariant, AppColors.lightOutlineVariant);
        expect(theme.scaffoldBackgroundColor, AppColors.lightSurface);
        expect(theme.useMaterial3, isTrue);

        final semantic = theme.extension<AppSemanticColors>();
        expect(semantic, isNotNull);
        expect(semantic!.success, AppColors.success);
        expect(semantic.warning, AppColors.warning);
        expect(semantic.accentOrange, AppColors.accentOrange);
        expect(theme.textTheme.displayLarge?.fontFamily, 'RedHatDisplay');
      },
    );

    test('dark theme exposes the dark colour scheme and semantic palette', () {
      final theme = AppTheme.dark();

      expect(theme.brightness, Brightness.dark);
      expect(theme.colorScheme.primary, AppColors.darkPrimary);
      expect(theme.colorScheme.secondary, AppColors.darkSecondary);
      expect(theme.colorScheme.surface, AppColors.darkSurface);
      expect(theme.colorScheme.onSurface, AppColors.darkOnSurface);

      final semantic = theme.extension<AppSemanticColors>();
      expect(semantic, isNotNull);
      expect(semantic!.success, const Color(0xFF4ADE80));
      expect(semantic.warning, const Color(0xFFFB923C));
    });

    test('semantic colours copyWith and lerp are implemented', () {
      const light = AppSemanticColors.light;
      final copied = light.copyWith(success: const Color(0xFF000000));
      expect(copied.success, const Color(0xFF000000));
      expect(copied.warning, light.warning);

      final mid = light.lerp(AppSemanticColors.dark, 0.5);
      expect(mid.success, isNot(light.success));
      expect(light.lerp(null, 0.5), light);
    });

    test('shared component themes follow the token radii and heights', () {
      final theme = AppTheme.light();
      final buttonStyle = theme.filledButtonTheme.style;
      final shape = buttonStyle?.shape?.resolve(
        <WidgetState>{},
      ) as RoundedRectangleBorder?;
      expect(shape?.borderRadius, BorderRadius.circular(AppRadius.md));
      expect(buttonStyle?.minimumSize?.resolve(<WidgetState>{})?.height, 48);

      final inputBorder =
          theme.inputDecorationTheme.border as OutlineInputBorder?;
      expect(inputBorder?.borderRadius, BorderRadius.circular(AppRadius.base));
      expect(theme.appBarTheme.toolbarHeight, 64);
    });
  });
}
