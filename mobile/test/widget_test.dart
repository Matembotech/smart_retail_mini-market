import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:smart_retail_pos/app/app.dart';
import 'package:smart_retail_pos/app/app_routes.dart';
import 'package:smart_retail_pos/app/router.dart';
import 'package:smart_retail_pos/core/design/app_spacing.dart';
import 'package:smart_retail_pos/core/storage/key_value_store.dart';
import 'package:smart_retail_pos/features/auth/application/auth_providers.dart';
import 'package:smart_retail_pos/features/auth/data/auth_session_store.dart';

import 'support/auth_fixtures.dart';
import 'support/fake_api_client.dart';
import 'support/fake_key_value_store.dart';

Future<void> _pumpApp(WidgetTester tester, FakeKeyValueStore store) async {
  final api = FakeApiClient();
  api.stubValue('GET', '/dashboard/summary', <String, dynamic>{});
  api.stubValue('GET', '/products', <dynamic>[]);
  api.stubValue('GET', '/categories', <dynamic>[]);
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        keyValueStoreProvider.overrideWith((ref) => store),
        apiClientProvider.overrideWith((ref) => api),
      ],
      child: const SmartRetailApp(),
    ),
  );
  await tester.pumpAndSettle();
}

GoRouter _router(WidgetTester tester) {
  final context = tester.element(find.byType(SmartRetailApp));
  return ProviderScope.containerOf(context).read(routerProvider);
}

void main() {
  testWidgets('holds the branded splash before showing onboarding', (
    tester,
  ) async {
    final store = FakeKeyValueStore();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [keyValueStoreProvider.overrideWith((ref) => store)],
        child: const SmartRetailApp(),
      ),
    );
    await tester.pump();

    expect(find.text('Smart Retail\nManagement'), findsOneWidget);
    expect(find.text('Loading your business...'), findsOneWidget);

    await tester.pump(AppDurations.splashHold);
    await tester.pumpAndSettle();

    expect(find.text('Smarter Retail\nfor a Growing Business'), findsOneWidget);
  });

  testWidgets('boots to onboarding when no session is stored', (tester) async {
    final store = FakeKeyValueStore();
    await _pumpApp(tester, store);

    expect(find.text('Smarter Retail\nfor a Growing Business'), findsOneWidget);
    expect(find.text('Get Started'), findsOneWidget);

    await tester.tap(find.text('Get Started'));
    await tester.pumpAndSettle();
    expect(find.text('Fast Checkout\nEven When Offline'), findsOneWidget);

    await tester.tap(find.text('Get Started'));
    await tester.pumpAndSettle();
    expect(find.text('Clear Control\nfor Shop Owners'), findsOneWidget);

    await tester.tap(find.text('Get Started'));
    await tester.pumpAndSettle();
    expect(find.text('Welcome Back!'), findsOneWidget);
    expect(find.text('Owners and employees sign in here'), findsOneWidget);
    expect(find.text('Login'), findsOneWidget);
  });

  testWidgets('exposes the restored auth state through Riverpod', (
    tester,
  ) async {
    final store = FakeKeyValueStore();
    await _pumpApp(tester, store);

    final container = ProviderScope.containerOf(
      tester.element(find.byType(SmartRetailApp)),
    );
    expect(container.read(authControllerProvider).value, isNull);
  });

  testWidgets('restores an owner session straight to the owner dashboard', (
    tester,
  ) async {
    final store = FakeKeyValueStore(<String, String>{
      AuthSessionStore.storageKey: jsonEncode(ownerSessionJson()),
    });
    await _pumpApp(tester, store);

    expect(find.text('Ibrahim Maulid'), findsOneWidget);
    expect(find.text('Owner'), findsOneWidget);
  });

  testWidgets('restores an employee session to POS checkout', (tester) async {
    final store = FakeKeyValueStore(<String, String>{
      AuthSessionStore.storageKey: jsonEncode(sampleSessionJson()),
    });
    await _pumpApp(tester, store);

    expect(find.text('POS'), findsOneWidget);
  });

  testWidgets('forces temporary-password users to the change password screen', (
    tester,
  ) async {
    final store = FakeKeyValueStore(<String, String>{
      AuthSessionStore.storageKey: jsonEncode(
        sampleSessionJson(user: sampleUserJson(mustChangePassword: true)),
      ),
    });
    await _pumpApp(tester, store);

    expect(find.text('Change Your Password'), findsOneWidget);

    _router(tester).go(AppRoutes.ownerDashboard);
    await tester.pumpAndSettle();
    expect(find.text('Change Your Password'), findsOneWidget);
  });

  testWidgets('sends logged-out users from protected routes to login', (
    tester,
  ) async {
    final store = FakeKeyValueStore();
    await _pumpApp(tester, store);

    _router(tester).go(AppRoutes.ownerDashboard);
    await tester.pumpAndSettle();
    expect(find.text('Welcome Back!'), findsOneWidget);

    _router(tester).go(AppRoutes.posCheckout);
    await tester.pumpAndSettle();
    expect(find.text('Login'), findsOneWidget);
  });

  testWidgets('keeps onboarding reachable while logged out', (tester) async {
    final store = FakeKeyValueStore();
    await _pumpApp(tester, store);

    _router(tester).go(AppRoutes.onboarding);
    await tester.pumpAndSettle();

    expect(find.text('Smarter Retail\nfor a Growing Business'), findsOneWidget);
    expect(find.text('Get Started'), findsOneWidget);
  });

  testWidgets('exposes POS routes to employees', (tester) async {
    final store = FakeKeyValueStore(<String, String>{
      AuthSessionStore.storageKey: jsonEncode(sampleSessionJson()),
    });
    await _pumpApp(tester, store);

    for (final entry in <String, String>{
      AppRoutes.productSearch: 'Product Search',
      AppRoutes.currentSale: 'Current Sale',
      AppRoutes.paymentConfirmation: 'Payment Method',
      AppRoutes.syncStatus: 'Sync Status',
    }.entries) {
      _router(tester).go(entry.key);
      await tester.pumpAndSettle();
      expect(find.text(entry.value), findsOneWidget, reason: entry.key);
    }
  });
}
