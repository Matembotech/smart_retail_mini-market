import 'package:material_ui/material_ui.dart';

import '../design/app_colors.dart';

/// Brand mark from the Stitch splash / onboarding screens.
///
/// The mark is a storefront awning above a shopping cart with growth bars and
/// an orange swoosh. It is painted from the original SVG geometry (180 × 140
/// view box) so it stays sharp at any size and needs no image assets.
class BrandMark extends StatelessWidget {
  const BrandMark({
    super.key,
    this.width = 144,
    this.height = 112,
    this.semanticsLabel,
  });

  final double width;
  final double height;

  /// Accessibility label announced for the image, typically the app title.
  final String? semanticsLabel;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final mark = ExcludeSemantics(
      child: CustomPaint(
        size: Size(width, height),
        painter: _BrandMarkPainter(
          primary: scheme.primary,
          cutout: scheme.surfaceContainerLowest,
          secondary: AppColors.lightSecondary,
          tertiary: AppColors.lightTertiary,
        ),
      ),
    );

    final label = semanticsLabel;
    if (label == null || label.isEmpty) return mark;
    return Semantics(image: true, label: label, child: mark);
  }
}

class _BrandMarkPainter extends CustomPainter {
  const _BrandMarkPainter({
    required this.primary,
    required this.cutout,
    required this.secondary,
    required this.tertiary,
  });

  final Color primary;
  final Color cutout;
  final Color secondary;
  final Color tertiary;

  static const Rect _speedLineOne = Rect.fromLTWH(14, 64, 24, 6);
  static const Rect _speedLineTwo = Rect.fromLTWH(22, 76, 20, 6);
  static const Rect _speedLineThree = Rect.fromLTWH(10, 88, 28, 6);
  static const List<Rect> _growthBars = <Rect>[
    Rect.fromLTWH(74, 74, 8, 18),
    Rect.fromLTWH(86, 66, 8, 26),
    Rect.fromLTWH(98, 58, 8, 34),
    Rect.fromLTWH(110, 52, 8, 36),
  ];

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;

    canvas.save();
    canvas.scale(size.width / 180, size.height / 140);

    final fill = Paint()
      ..style = PaintingStyle.fill
      ..isAntiAlias = true;
    final stroke = Paint()
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..isAntiAlias = true;

    // Awning canopy with cut-out stripes and scalloped edge.
    fill.color = primary;
    canvas.drawPath(_awning(), fill);
    fill.color = cutout;
    canvas.drawPath(_awningStripes(), fill);
    fill.color = primary;
    canvas.drawPath(_awningScallops(), fill);

    // Speed lines.
    fill.color = secondary;
    canvas.drawRRect(
      RRect.fromRectAndRadius(_speedLineOne, const Radius.circular(3)),
      fill,
    );
    fill.color = tertiary;
    canvas.drawRRect(
      RRect.fromRectAndRadius(_speedLineTwo, const Radius.circular(3)),
      fill,
    );
    fill.color = primary;
    canvas.drawRRect(
      RRect.fromRectAndRadius(_speedLineThree, const Radius.circular(3)),
      fill,
    );

    // Growth bars inside the cart.
    fill.color = secondary;
    for (final bar in _growthBars) {
      canvas.drawRRect(
        RRect.fromRectAndRadius(bar, const Radius.circular(1.5)),
        fill,
      );
    }

    // Cart handle and basket.
    stroke
      ..color = primary
      ..strokeWidth = 6.5;
    canvas.drawPath(_cartHandle(), stroke);
    stroke.strokeWidth = 5;
    canvas.drawPath(_cartBasket(), stroke);

    // Wheels.
    fill.color = primary;
    canvas.drawCircle(const Offset(74, 118), 8, fill);
    canvas.drawCircle(const Offset(114, 118), 8, fill);

    // Orange dynamic swoosh.
    fill.color = tertiary;
    canvas.drawPath(_swoosh(), fill);

    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _BrandMarkPainter oldDelegate) {
    return oldDelegate.primary != primary ||
        oldDelegate.cutout != cutout ||
        oldDelegate.secondary != secondary ||
        oldDelegate.tertiary != tertiary;
  }

  static Path _awning() {
    return Path()
      ..moveTo(44, 36)
      ..lineTo(56, 14)
      ..lineTo(124, 14)
      ..lineTo(136, 36)
      ..close();
  }

  static Path _awningStripes() {
    return Path()
      ..moveTo(58, 14)
      ..lineTo(52, 36)
      ..lineTo(66, 36)
      ..lineTo(70, 14)
      ..close()
      ..moveTo(84, 14)
      ..lineTo(82, 36)
      ..lineTo(98, 36)
      ..lineTo(96, 14)
      ..close()
      ..moveTo(110, 14)
      ..lineTo(114, 36)
      ..lineTo(128, 36)
      ..lineTo(122, 14)
      ..close();
  }

  static Path _awningScallops() {
    return Path()
      ..moveTo(44, 36)
      ..cubicTo(44, 41.5, 48.5, 46, 54, 46)
      ..cubicTo(59.5, 46, 64, 41.5, 64, 36)
      ..cubicTo(64, 41.5, 68.5, 46, 74, 46)
      ..cubicTo(79.5, 46, 84, 41.5, 84, 36)
      ..cubicTo(84, 41.5, 88.5, 46, 94, 46)
      ..cubicTo(99.5, 46, 104, 41.5, 104, 36)
      ..cubicTo(104, 41.5, 108.5, 46, 114, 46)
      ..cubicTo(119.5, 46, 124, 41.5, 124, 36)
      ..cubicTo(124, 41.5, 128.5, 46, 134, 46)
      ..cubicTo(135.2, 46, 136, 45, 136, 43.5)
      ..lineTo(136, 36)
      ..lineTo(44, 36)
      ..close();
  }

  static Path _cartHandle() {
    return Path()
      ..moveTo(40, 54)
      ..lineTo(54, 54)
      ..lineTo(66, 104)
      ..lineTo(120, 104);
  }

  static Path _cartBasket() {
    return Path()
      ..moveTo(58, 64)
      ..lineTo(130, 64)
      ..lineTo(122, 98)
      ..lineTo(65, 98);
  }

  static Path _swoosh() {
    return Path()
      ..moveTo(38, 106)
      ..cubicTo(82, 106, 134, 74, 142, 42)
      ..cubicTo(145, 31, 138, 25, 133, 24)
      ..cubicTo(144, 26, 153, 36, 149, 52)
      ..cubicTo(141, 84, 94, 114, 38, 106)
      ..close();
  }
}
