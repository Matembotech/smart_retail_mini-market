import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:smart_retail_pos/core/config/app_config.dart';
import 'package:smart_retail_pos/features/splash/application/splash_hold_provider.dart';
import 'package:smart_retail_pos/features/splash/presentation/splash_screen.dart';
import 'package:smart_retail_pos/l10n/generated/app_localizations.dart';

Widget _app({Locale locale = const Locale('en')}) {
  return ProviderScope(
    child: MaterialApp(
      locale: locale,
      localizationsDelegates: const <LocalizationsDelegate<dynamic>>[
        AppLocalizations.delegate,
        ...GlobalMaterialLocalizations.delegates,
      ],
      supportedLocales: AppLocalizations.supportedLocales,
      home: const SplashScreen(),
    ),
  );
}

void _usePhoneViewport(
  WidgetTester tester, {
  Size size = const Size(390, 844),
}) {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}

void main() {
  testWidgets('renders the Stitch brand lockup and loading state', (
    tester,
  ) async {
    _usePhoneViewport(tester);

    await tester.pumpWidget(_app());
    await tester.pump(const Duration(milliseconds: 100));

    expect(find.text('Smart Retail\nManagement'), findsOneWidget);
    expect(find.text('Manage'), findsOneWidget);
    expect(find.text('Sell'), findsOneWidget);
    expect(find.text('Grow'), findsOneWidget);
    expect(find.text('Loading your business...'), findsOneWidget);
    expect(find.text('Smart Retail Management'), findsOneWidget);
    expect(find.text('v${AppConfig.appVersion}'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('renders Swahili copy', (tester) async {
    _usePhoneViewport(tester);

    await tester.pumpWidget(_app(locale: const Locale('sw')));
    await tester.pump(const Duration(milliseconds: 100));

    expect(find.text('Usimamizi wa\nDuka Mahiri'), findsOneWidget);
    expect(find.text('Simamia'), findsOneWidget);
    expect(find.text('Uza'), findsOneWidget);
    expect(find.text('Kukua'), findsOneWidget);
    expect(find.text('Inapakia biashara yako...'), findsOneWidget);
    expect(find.text('Usimamizi wa Duka Mahiri'), findsOneWidget);
  });

  testWidgets('fits on a short phone without overflowing', (tester) async {
    _usePhoneViewport(tester, size: const Size(320, 568));

    await tester.pumpWidget(_app());
    await tester.pump(const Duration(milliseconds: 100));

    expect(tester.takeException(), isNull);
    expect(find.text('Smart Retail\nManagement'), findsOneWidget);
  });

  testWidgets('tapping the loading link ends the splash hold', (tester) async {
    _usePhoneViewport(tester);

    await tester.pumpWidget(_app());
    await tester.pump(const Duration(milliseconds: 100));

    final container = ProviderScope.containerOf(
      tester.element(find.byType(SplashScreen)),
    );
    expect(container.read(splashHoldProvider), isFalse);

    await tester.tap(find.text('Loading your business...'));
    await tester.pump();

    expect(container.read(splashHoldProvider), isTrue);
  });
}
