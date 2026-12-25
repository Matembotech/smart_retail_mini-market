import 'package:flutter_test/flutter_test.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';
import 'package:smart_retail_pos/core/design/app_theme.dart';
import 'package:smart_retail_pos/core/widgets/app_button.dart';
import 'package:smart_retail_pos/core/widgets/app_card.dart';
import 'package:smart_retail_pos/core/widgets/app_logo.dart';
import 'package:smart_retail_pos/core/widgets/app_text_field.dart';
import 'package:smart_retail_pos/core/widgets/feedback_views.dart';
import 'package:smart_retail_pos/core/widgets/status_chip.dart';
import 'package:smart_retail_pos/l10n/generated/app_localizations.dart';

Future<void> _pumpWidget(WidgetTester tester, Widget child) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light(),
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      home: Scaffold(
        body: Center(
          child: Padding(padding: const EdgeInsets.all(16), child: child),
        ),
      ),
    ),
  );
}

void main() {
  group('AppButton', () {
    testWidgets('invokes onPressed and shows its label and icon', (
      tester,
    ) async {
      var taps = 0;
      await _pumpWidget(
        tester,
        AppButton(
          label: 'Sign In',
          icon: Symbols.login,
          onPressed: () => taps += 1,
        ),
      );

      expect(find.text('Sign In'), findsOneWidget);
      expect(find.byIcon(Symbols.login), findsOneWidget);

      await tester.tap(find.byType(FilledButton));
      expect(taps, 1);
    });

    testWidgets('disables interaction and shows a spinner while loading', (
      tester,
    ) async {
      var taps = 0;
      await _pumpWidget(
        tester,
        AppButton(label: 'Save', isLoading: true, onPressed: () => taps += 1),
      );

      expect(find.byType(CircularProgressIndicator), findsOneWidget);
      expect(find.text('Save'), findsOneWidget);
      await tester.tap(find.byType(FilledButton));
      expect(taps, 0);
    });

    testWidgets('renders every variant', (tester) async {
      await _pumpWidget(
        tester,
        Column(
          mainAxisSize: MainAxisSize.min,
          children: const <Widget>[
            AppButton(label: 'Primary', expand: false),
            AppButton(
              label: 'Secondary',
              variant: AppButtonVariant.secondary,
              expand: false,
            ),
            AppButton(
              label: 'Text',
              variant: AppButtonVariant.text,
              expand: false,
            ),
            AppButton(
              label: 'Danger',
              variant: AppButtonVariant.danger,
              expand: false,
            ),
          ],
        ),
      );

      expect(find.text('Primary'), findsOneWidget);
      expect(find.text('Secondary'), findsOneWidget);
      expect(find.text('Text'), findsOneWidget);
      expect(find.text('Danger'), findsOneWidget);
      expect(find.byType(OutlinedButton), findsOneWidget);
      expect(find.byType(TextButton), findsOneWidget);
      expect(find.byType(FilledButton), findsNWidgets(2));
    });
  });

  group('AppTextField', () {
    testWidgets('toggles password visibility', (tester) async {
      final controller = TextEditingController();
      addTearDown(controller.dispose);
      await _pumpWidget(
        tester,
        AppTextField(
          controller: controller,
          label: 'Password',
          obscureText: true,
        ),
      );

      EditableText editable() =>
          tester.widget<EditableText>(find.byType(EditableText));
      expect(editable().obscureText, isTrue);
      expect(find.byIcon(Symbols.visibility), findsOneWidget);

      await tester.tap(find.byIcon(Symbols.visibility));
      await tester.pump();

      expect(editable().obscureText, isFalse);
      expect(find.byIcon(Symbols.visibility_off), findsOneWidget);

      await tester.enterText(find.byType(TextFormField), 'TempPass123!@#');
      expect(controller.text, 'TempPass123!@#');
    });

    testWidgets('does not show a visibility toggle for plain fields', (
      tester,
    ) async {
      await _pumpWidget(
        tester,
        AppTextField(
          label: 'Username',
          prefixIcon: Symbols.person,
          hintText: 'cashier1',
        ),
      );

      expect(find.byIcon(Symbols.person), findsOneWidget);
      expect(find.byIcon(Symbols.visibility), findsNothing);
      expect(find.text('cashier1'), findsOneWidget);
    });

    testWidgets('runs validators on submit', (tester) async {
      final formKey = GlobalKey<FormState>();
      await _pumpWidget(
        tester,
        Form(
          key: formKey,
          child: AppTextField(
            label: 'Email',
            validator: (value) =>
                (value ?? '').contains('@') ? null : 'Enter a valid email.',
          ),
        ),
      );

      expect(formKey.currentState!.validate(), isFalse);
      await tester.pump();
      expect(find.text('Enter a valid email.'), findsOneWidget);
    });
  });

  group('StatusChip', () {
    testWidgets('renders labels for each tone', (tester) async {
      await _pumpWidget(
        tester,
        const Wrap(
          spacing: 8,
          runSpacing: 8,
          children: <Widget>[
            StatusChip(label: 'Draft'),
            StatusChip(label: 'Syncing', tone: AppStatusTone.info),
            StatusChip(label: 'Synced', tone: AppStatusTone.success),
            StatusChip(label: 'Pending', tone: AppStatusTone.warning),
            StatusChip(label: 'Failed', tone: AppStatusTone.error),
          ],
        ),
      );

      expect(find.text('Draft'), findsOneWidget);
      expect(find.text('Syncing'), findsOneWidget);
      expect(find.text('Synced'), findsOneWidget);
      expect(find.text('Pending'), findsOneWidget);
      expect(find.text('Failed'), findsOneWidget);
    });
  });

  group('Shared surfaces', () {
    testWidgets('AppCard handles taps', (tester) async {
      var taps = 0;
      await _pumpWidget(
        tester,
        AppCard(onTap: () => taps += 1, child: const Text('Product row')),
      );

      await tester.tap(find.text('Product row'));
      expect(taps, 1);
    });

    testWidgets('AppLogo renders the brand icon', (tester) async {
      await _pumpWidget(tester, const AppLogo());

      expect(find.byIcon(Symbols.shopping_cart), findsOneWidget);
    });
  });

  group('Feedback views', () {
    testWidgets('AppLoadingView shows the localized default message', (
      tester,
    ) async {
      await _pumpWidget(tester, const AppLoadingView());

      expect(find.byType(CircularProgressIndicator), findsOneWidget);
      expect(find.text('Loading…'), findsOneWidget);
    });

    testWidgets('AppErrorView exposes a retry action', (tester) async {
      var retries = 0;
      await _pumpWidget(
        tester,
        AppErrorView(
          message: 'Cannot reach the server.',
          onRetry: () => retries += 1,
        ),
      );

      expect(find.text('Cannot reach the server.'), findsOneWidget);
      await tester.tap(find.text('Retry'));
      expect(retries, 1);
    });

    testWidgets('AppEmptyView renders title, message and action', (
      tester,
    ) async {
      var taps = 0;
      await _pumpWidget(
        tester,
        AppEmptyView(
          title: 'No products yet',
          message: 'Add products to start selling.',
          action: AppButton(
            label: 'Add product',
            expand: false,
            onPressed: () => taps += 1,
          ),
        ),
      );

      expect(find.text('No products yet'), findsOneWidget);
      expect(find.text('Add products to start selling.'), findsOneWidget);
      await tester.tap(find.text('Add product'));
      expect(taps, 1);
    });
  });
}
