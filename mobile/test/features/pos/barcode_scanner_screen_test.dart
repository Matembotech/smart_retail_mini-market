import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:smart_retail_pos/core/design/app_theme.dart';
import 'package:smart_retail_pos/features/pos/presentation/barcode_scanner_screen.dart';

Widget _launcher({
  required ValueChanged<List<String>?> onResult,
  required Widget Function(BuildContext, ValueChanged<String>) scannerBuilder,
}) {
  return MaterialApp(
    theme: AppTheme.light(),
    home: Builder(
      builder: (context) => Scaffold(
        body: Center(
          child: ElevatedButton(
            onPressed: () async {
              final result = await Navigator.of(context).push<List<String>>(
                MaterialPageRoute<List<String>>(
                  builder: (_) =>
                      BarcodeScannerScreen(scannerBuilder: scannerBuilder),
                ),
              );
              onResult(result);
            },
            child: const Text('Launch scanner'),
          ),
        ),
      ),
    ),
  );
}

Widget _simulatedCamera(
  BuildContext context,
  ValueChanged<String> onDetected,
  List<String> codes,
) {
  return Center(
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        for (final code in codes)
          ElevatedButton(
            onPressed: () => onDetected(code),
            child: Text('Simulate scan $code'),
          ),
      ],
    ),
  );
}

void main() {
  testWidgets('camera detections accumulate until the user adds them to cart', (
    tester,
  ) async {
    List<String>? result;
    await tester.pumpWidget(
      _launcher(
        onResult: (value) => result = value,
        scannerBuilder: (context, onDetected) => _simulatedCamera(
          context,
          onDetected,
          const <String>['6901234567890', '4006381333931'],
        ),
      ),
    );

    await tester.tap(find.text('Launch scanner'));
    await tester.pumpAndSettle();

    expect(find.text('Scan Barcode'), findsOneWidget);
    expect(find.text('Align the barcode inside the frame'), findsOneWidget);
    expect(find.text('Enter barcode manually'), findsOneWidget);
    expect(find.text('Add 0 items to cart'), findsOneWidget);

    await tester.tap(find.text('Simulate scan 6901234567890'));
    await tester.pumpAndSettle();

    // The scanner stays open so another product can be scanned.
    expect(find.text('Scan Barcode'), findsOneWidget);
    expect(find.text('Scanned items (1)'), findsOneWidget);
    expect(find.text('Add 1 item to cart'), findsOneWidget);
    expect(result, isNull);

    // A rapid duplicate camera detection of the same code is ignored.
    await tester.tap(find.text('Simulate scan 6901234567890'));
    await tester.pumpAndSettle();
    expect(find.text('Scanned items (1)'), findsOneWidget);

    await tester.tap(find.text('Simulate scan 4006381333931'));
    await tester.pumpAndSettle();
    expect(find.text('Scanned items (2)'), findsOneWidget);
    expect(find.text('Add 2 items to cart'), findsOneWidget);

    await tester.tap(find.text('Add 2 items to cart'));
    await tester.pumpAndSettle();

    expect(result, <String>['6901234567890', '4006381333931']);
    expect(find.text('Launch scanner'), findsOneWidget);
  });

  testWidgets('falls back to manual barcode entry and trims the value', (
    tester,
  ) async {
    List<String>? result;
    await tester.pumpWidget(
      _launcher(
        onResult: (value) => result = value,
        scannerBuilder: (_, _) => const ColoredBox(color: Colors.black),
      ),
    );

    await tester.tap(find.text('Launch scanner'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Enter barcode manually'));
    await tester.pumpAndSettle();
    expect(find.text('Enter barcode manually'), findsNWidgets(2));

    await tester.enterText(find.byType(TextField), '  1234567890128  ');
    await tester.tap(find.text('Add'));
    await tester.pumpAndSettle();

    expect(find.text('Scanned items (1)'), findsOneWidget);
    expect(find.text('1234567890128'), findsOneWidget);

    await tester.tap(find.text('Add 1 item to cart'));
    await tester.pumpAndSettle();

    expect(result, <String>['1234567890128']);
    expect(find.text('Launch scanner'), findsOneWidget);
  });

  testWidgets('cancelling manual entry keeps the scanner open', (tester) async {
    await tester.pumpWidget(
      _launcher(
        onResult: (_) => fail('Scanner should not have returned a result'),
        scannerBuilder: (_, _) => const ColoredBox(color: Colors.black),
      ),
    );

    await tester.tap(find.text('Launch scanner'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Enter barcode manually'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();

    expect(find.text('Scan Barcode'), findsOneWidget);
    expect(find.text('Scanned items'), findsOneWidget);
    expect(find.text('Add 0 items to cart'), findsOneWidget);
  });

  testWidgets(
    'duplicate scans are grouped and individual items can be removed',
    (tester) async {
      List<String>? result;
      await tester.pumpWidget(
        _launcher(
          onResult: (value) => result = value,
          scannerBuilder: (context, onDetected) => _simulatedCamera(
            context,
            onDetected,
            const <String>['1234567890128'],
          ),
        ),
      );

      await tester.tap(find.text('Launch scanner'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Simulate scan 1234567890128'));
      await tester.pumpAndSettle();

      // Manual entry bypasses the camera cooldown, allowing the same product to
      // be added twice deliberately.
      await tester.tap(find.text('Enter barcode manually'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), '1234567890128');
      await tester.tap(find.text('Add'));
      await tester.pumpAndSettle();

      expect(find.text('Scanned items (2)'), findsOneWidget);
      expect(find.text('×2'), findsOneWidget);

      await tester.tap(find.byTooltip('Remove 1234567890128'));
      await tester.pumpAndSettle();
      expect(find.text('Scanned items (1)'), findsOneWidget);
      expect(find.text('×2'), findsNothing);

      await tester.tap(find.text('Add 1 item to cart'));
      await tester.pumpAndSettle();
      expect(result, <String>['1234567890128']);
    },
  );
}
