import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:smart_retail_pos/core/design/app_theme.dart';
import 'package:smart_retail_pos/features/pos/presentation/barcode_scanner_screen.dart';

Widget _launcher({
  required ValueChanged<String?> onResult,
  required Widget Function(BuildContext, ValueChanged<String>) scannerBuilder,
}) {
  return MaterialApp(
    theme: AppTheme.light(),
    home: Builder(
      builder: (context) => Scaffold(
        body: Center(
          child: ElevatedButton(
            onPressed: () async {
              final result = await Navigator.of(context).push<String>(
                MaterialPageRoute<String>(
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

void main() {
  testWidgets('returns the barcode detected by the camera preview', (
    tester,
  ) async {
    String? result = 'unchanged';
    await tester.pumpWidget(
      _launcher(
        onResult: (value) => result = value,
        scannerBuilder: (context, onDetected) => Center(
          child: ElevatedButton(
            onPressed: () => onDetected('6901234567890'),
            child: const Text('Simulate scan'),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Launch scanner'));
    await tester.pumpAndSettle();

    expect(find.text('Scan Barcode'), findsOneWidget);
    expect(find.text('Align the barcode inside the frame'), findsOneWidget);
    expect(find.text('Enter barcode manually'), findsOneWidget);

    await tester.tap(find.text('Simulate scan'));
    await tester.pumpAndSettle();

    expect(result, '6901234567890');
    expect(find.text('Launch scanner'), findsOneWidget);
  });

  testWidgets('falls back to manual barcode entry and trims the value', (
    tester,
  ) async {
    String? result;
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

    expect(result, '1234567890128');
    expect(find.text('Launch scanner'), findsOneWidget);
  });

  testWidgets('cancelling manual entry keeps the scanner open', (tester) async {
    String? result = 'unchanged';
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

    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();

    expect(result, 'unchanged');
    expect(find.text('Scan Barcode'), findsOneWidget);
  });
}
