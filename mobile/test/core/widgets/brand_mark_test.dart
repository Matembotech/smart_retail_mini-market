import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:smart_retail_pos/core/widgets/brand_mark.dart';

void main() {
  testWidgets('paints at the requested size', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: Center(child: BrandMark(width: 144, height: 112))),
      ),
    );

    expect(tester.getSize(find.byType(BrandMark)), const Size(144, 112));
  });

  testWidgets('exposes an accessibility label when provided', (tester) async {
    final handle = tester.ensureSemantics();

    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Center(
            child: BrandMark(semanticsLabel: 'Smart Retail Management'),
          ),
        ),
      ),
    );

    expect(find.bySemanticsLabel('Smart Retail Management'), findsOneWidget);
    handle.dispose();
  });
}
