import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/app_config.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/widgets/brand_mark.dart';
import '../../../l10n/generated/app_localizations.dart';
import '../application/splash_hold_provider.dart';

/// Branded splash shown while the stored session is restored.
///
/// This is the Stitch "Splash Screen": a white surface with a soft blue curve,
/// a blurred aisle photo, the Smart Retail brand lockup, a rotating two-tone
/// spinner and the curved teal/orange/navy footer.
class SplashScreen extends ConsumerStatefulWidget {
  const SplashScreen({super.key});

  @override
  ConsumerState<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends ConsumerState<SplashScreen>
    with SingleTickerProviderStateMixin {
  late final AnimationController _spinner = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1400),
  )..repeat();

  @override
  void dispose() {
    _spinner.dispose();
    super.dispose();
  }

  /// Ends the splash hold early so the router can continue to the next screen.
  void _continue() {
    ref.read(splashHoldProvider.notifier).release();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final bottomInset = MediaQuery.paddingOf(context).bottom;

    return Scaffold(
      backgroundColor: scheme.surfaceContainerLowest,
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: SizedBox.expand(
            child: ColoredBox(
              color: scheme.surfaceContainerLowest,
              child: Stack(
                fit: StackFit.expand,
                children: [
                  Positioned(
                    top: 0,
                    left: 0,
                    right: 0,
                    height: 256,
                    child: IgnorePointer(
                      child: CustomPaint(
                        painter: _TopCurvePainter(
                          color: scheme.onPrimaryContainer.withValues(
                            alpha: 0.5,
                          ),
                        ),
                      ),
                    ),
                  ),
                  Positioned(
                    left: 0,
                    right: 0,
                    bottom: 0,
                    height: 320,
                    child: IgnorePointer(
                      child: _AisleBackdrop(
                        surface: scheme.surfaceContainerLowest,
                      ),
                    ),
                  ),
                  SafeArea(
                    bottom: false,
                    child: Column(
                      children: [
                        const SizedBox(height: AppSpacing.xl),
                        Expanded(
                          child: Center(
                            child: SingleChildScrollView(
                              padding: const EdgeInsets.symmetric(
                                horizontal: AppSpacing.pageMargin,
                              ),
                              child: _BrandLockup(
                                spinner: _spinner,
                                l10n: l10n,
                                scheme: scheme,
                                onContinue: _continue,
                              ),
                            ),
                          ),
                        ),
                        SizedBox(height: 112 + bottomInset),
                      ],
                    ),
                  ),
                  Positioned(
                    left: 0,
                    right: 0,
                    bottom: 0,
                    child: _SplashFooter(
                      bottomInset: bottomInset,
                      label: l10n.appTitle,
                      version: AppConfig.appVersion,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Softly blurred supermarket aisle behind the lower half of the screen.
class _AisleBackdrop extends StatelessWidget {
  const _AisleBackdrop({required this.surface});

  final Color surface;

  @override
  Widget build(BuildContext context) {
    return Stack(
      fit: StackFit.expand,
      children: [
        Opacity(
          opacity: 0.35,
          child: Image.asset(
            'assets/images/splash_aisle.jpg',
            fit: BoxFit.cover,
            alignment: Alignment.bottomCenter,
            filterQuality: FilterQuality.medium,
            errorBuilder: (context, error, stackTrace) =>
                const SizedBox.shrink(),
          ),
        ),
        DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [
                surface,
                surface.withValues(alpha: 0.7),
                surface.withValues(alpha: 0),
              ],
              stops: const [0, 0.45, 1],
            ),
          ),
        ),
      ],
    );
  }
}

/// Logo, two-line title, "Manage · Sell · Grow" tagline and loading state.
class _BrandLockup extends StatelessWidget {
  const _BrandLockup({
    required this.spinner,
    required this.l10n,
    required this.scheme,
    required this.onContinue,
  });

  final Animation<double> spinner;
  final AppLocalizations l10n;
  final ColorScheme scheme;
  final VoidCallback onContinue;

  @override
  Widget build(BuildContext context) {
    final taglineStyle = AppTypography.titleMedium.copyWith(
      color: scheme.primary,
      fontStyle: FontStyle.italic,
    );

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        BrandMark(width: 144, height: 112, semanticsLabel: l10n.appTitle),
        const SizedBox(height: AppSpacing.lg),
        Text(
          l10n.splashTitle,
          textAlign: TextAlign.center,
          style: AppTypography.displayLargeMobile.copyWith(
            color: scheme.primary,
          ),
        ),
        const SizedBox(height: AppSpacing.sm),
        Wrap(
          alignment: WrapAlignment.center,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: AppSpacing.sm,
          runSpacing: AppSpacing.xs,
          children: [
            Text(l10n.splashManage, style: taglineStyle),
            _TaglineDot(color: scheme.tertiary),
            Text(l10n.splashSell, style: taglineStyle),
            _TaglineDot(color: scheme.tertiary),
            Text(l10n.splashGrow, style: taglineStyle),
          ],
        ),
        const SizedBox(height: AppSpacing.sm),
        SizedBox(
          width: 192,
          height: 12,
          child: CustomPaint(
            painter: _ArcUnderlinePainter(color: scheme.tertiary),
          ),
        ),
        // 16 (main gap) + 16 (loading link top margin) from the Stitch layout.
        const SizedBox(height: AppSpacing.lg * 2),
        Semantics(
          button: true,
          container: true,
          label: l10n.splashContinue,
          onTap: onContinue,
          child: InkWell(
            onTap: onContinue,
            borderRadius: BorderRadius.circular(AppRadius.full),
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.sm),
              child: ExcludeSemantics(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    _SplashSpinner(
                      animation: spinner,
                      primary: scheme.primary,
                      secondary: scheme.secondary,
                    ),
                    const SizedBox(height: AppSpacing.md),
                    Text(
                      l10n.splashLoading,
                      textAlign: TextAlign.center,
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.primary,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _TaglineDot extends StatelessWidget {
  const _TaglineDot({required this.color});

  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 6,
      height: 6,
      decoration: BoxDecoration(color: color, shape: BoxShape.circle),
    );
  }
}

class _SplashSpinner extends StatelessWidget {
  const _SplashSpinner({
    required this.animation,
    required this.primary,
    required this.secondary,
  });

  final Animation<double> animation;
  final Color primary;
  final Color secondary;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: animation,
      builder: (context, child) {
        return Transform.rotate(
          angle: animation.value * 2 * math.pi,
          child: child,
        );
      },
      child: CustomPaint(
        size: const Size(48, 48),
        painter: _SplashSpinnerPainter(primary: primary, secondary: secondary),
      ),
    );
  }
}

class _SplashFooter extends StatelessWidget {
  const _SplashFooter({
    required this.bottomInset,
    required this.label,
    required this.version,
  });

  final double bottomInset;
  final String label;
  final String version;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;

    return SizedBox(
      height: 112 + bottomInset,
      child: Stack(
        children: [
          Positioned(
            top: 0,
            left: 0,
            right: 0,
            height: 112,
            child: CustomPaint(
              painter: _FooterWavePainter(
                primary: scheme.primary,
                secondary: scheme.secondary,
                tertiary: scheme.tertiary,
              ),
            ),
          ),
          if (bottomInset > 0)
            Positioned(
              left: 0,
              right: 0,
              bottom: 0,
              height: bottomInset,
              child: ColoredBox(color: scheme.primary),
            ),
          Positioned(
            left: 0,
            right: 0,
            bottom: AppSpacing.lg + bottomInset,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  label,
                  textAlign: TextAlign.center,
                  style: AppTypography.labelMedium.copyWith(
                    color: scheme.onPrimary,
                  ),
                ),
                const SizedBox(height: AppSpacing.xs),
                Text(
                  'v$version',
                  style: AppTypography.monoSmall.copyWith(
                    color: scheme.onPrimary.withValues(alpha: 0.9),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _TopCurvePainter extends CustomPainter {
  const _TopCurvePainter({required this.color});

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    canvas.save();
    canvas.scale(size.width / 390, size.height / 260);
    final path = Path()
      ..moveTo(0, 0)
      ..lineTo(390, 0)
      ..lineTo(390, 52)
      ..cubicTo(265, 40, 120, 115, 0, 240)
      ..close();
    canvas.drawPath(path, Paint()..color = color);
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _TopCurvePainter oldDelegate) {
    return oldDelegate.color != color;
  }
}

class _FooterWavePainter extends CustomPainter {
  const _FooterWavePainter({
    required this.primary,
    required this.secondary,
    required this.tertiary,
  });

  final Color primary;
  final Color secondary;
  final Color tertiary;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    canvas.save();
    canvas.scale(size.width / 390, size.height / 112);

    final paint = Paint()
      ..style = PaintingStyle.fill
      ..isAntiAlias = true;

    paint.color = secondary;
    canvas.drawPath(
      Path()
        ..moveTo(0, 10)
        ..cubicTo(90, 36, 175, 68, 265, 62)
        ..lineTo(0, 112)
        ..lineTo(0, 10)
        ..close(),
      paint,
    );

    paint.color = tertiary;
    canvas.drawPath(
      Path()
        ..moveTo(390, 0)
        ..cubicTo(325, 32, 250, 56, 170, 68)
        ..lineTo(390, 112)
        ..lineTo(390, 0)
        ..close(),
      paint,
    );

    paint.color = primary;
    canvas.drawPath(
      Path()
        ..moveTo(0, 56)
        ..cubicTo(95, 28, 215, 78, 390, 22)
        ..lineTo(390, 112)
        ..lineTo(0, 112)
        ..lineTo(0, 56)
        ..close(),
      paint,
    );

    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _FooterWavePainter oldDelegate) {
    return oldDelegate.primary != primary ||
        oldDelegate.secondary != secondary ||
        oldDelegate.tertiary != tertiary;
  }
}

class _ArcUnderlinePainter extends CustomPainter {
  const _ArcUnderlinePainter({required this.color});

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    canvas.save();
    canvas.scale(size.width / 220, size.height / 14);
    final path = Path()
      ..moveTo(6, 12)
      ..cubicTo(68, 1, 152, 1, 214, 12)
      ..cubicTo(152, 5, 68, 5, 6, 12)
      ..close();
    canvas.drawPath(path, Paint()..color = color);
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _ArcUnderlinePainter oldDelegate) {
    return oldDelegate.color != color;
  }
}

class _SplashSpinnerPainter extends CustomPainter {
  const _SplashSpinnerPainter({required this.primary, required this.secondary});

  final Color primary;
  final Color secondary;

  static const double _radius = 19;
  static const double _circumference = 2 * math.pi * _radius;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Rect.fromCircle(
      center: Offset(size.width / 2, size.height / 2),
      radius: _radius,
    );
    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5
      ..strokeCap = StrokeCap.round
      ..isAntiAlias = true;

    paint.color = primary;
    canvas.drawArc(rect, 0, 2 * math.pi * 60 / _circumference, false, paint);

    paint.color = secondary;
    canvas.drawArc(
      rect,
      -2 * math.pi * 62 / _circumference,
      2 * math.pi * 55 / _circumference,
      false,
      paint,
    );
  }

  @override
  bool shouldRepaint(covariant _SplashSpinnerPainter oldDelegate) {
    return oldDelegate.primary != primary || oldDelegate.secondary != secondary;
  }
}
