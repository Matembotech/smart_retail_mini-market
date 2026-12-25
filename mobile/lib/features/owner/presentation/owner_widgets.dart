import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/utils/money_formatter.dart';
import '../../../core/widgets/status_chip.dart';

/// Formats decimal quantities without unnecessary trailing zeros (e.g. `10.0000` → `10`).
String formatQuantity(Object? value) {
  final text = value?.toString().trim() ?? '';
  if (text.isEmpty) return '—';
  final parsed = MoneyFormatter.toDouble(text);
  if (parsed == null) return text;
  if (parsed == parsed.roundToDouble()) return parsed.toInt().toString();
  return parsed
      .toStringAsFixed(4)
      .replaceFirst(RegExp(r'0+$'), '')
      .replaceFirst(RegExp(r'\.$'), '');
}

/// Strips grouping separators so user input like `25,000` reaches the API as `25000`.
String normalizeDecimalInput(String value) => value.trim().replaceAll(',', '');

AppStatusTone purchaseStatusTone(String status) => switch (status) {
  'partially_received' => AppStatusTone.info,
  'received' => AppStatusTone.success,
  'cancelled' => AppStatusTone.error,
  _ => AppStatusTone.neutral,
};

AppStatusTone reportStatusTone(String status) => switch (status) {
  'completed' => AppStatusTone.success,
  'failed' => AppStatusTone.error,
  'pending' || 'generating' => AppStatusTone.info,
  _ => AppStatusTone.neutral,
};

void showOwnerSnackBar(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}

/// Opens a scrollable bottom sheet matching the owner dashboard's width and spacing.
Future<T?> showOwnerSheet<T>(
  BuildContext context, {
  required String title,
  required WidgetBuilder builder,
}) {
  return showModalBottomSheet<T>(
    context: context,
    isScrollControlled: true,
    builder: (sheetContext) {
      final scheme = Theme.of(sheetContext).colorScheme;
      return Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(sheetContext).bottom,
        ),
        child: SafeArea(
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 390),
              child: SingleChildScrollView(
                padding: const EdgeInsets.fromLTRB(
                  AppSpacing.xl,
                  AppSpacing.lg,
                  AppSpacing.xl,
                  AppSpacing.xl,
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            title,
                            style: AppTypography.headlineMedium.copyWith(
                              color: scheme.onSurface,
                            ),
                          ),
                        ),
                        IconButton(
                          tooltip: 'Close',
                          onPressed: () => Navigator.of(sheetContext).pop(),
                          icon: const Icon(Symbols.close),
                        ),
                      ],
                    ),
                    const SizedBox(height: AppSpacing.md),
                    builder(sheetContext),
                  ],
                ),
              ),
            ),
          ),
        ),
      );
    },
  );
}

class OwnerLabeledField extends StatelessWidget {
  const OwnerLabeledField({
    super.key,
    required this.label,
    required this.child,
  });

  final String label;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.xs),
          child: Text(
            label,
            style: AppTypography.labelMedium.copyWith(color: scheme.onSurface),
          ),
        ),
        child,
      ],
    );
  }
}

class OwnerErrorBanner extends StatelessWidget {
  const OwnerErrorBanner({super.key, required this.message});

  final String message;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.sm),
      decoration: BoxDecoration(
        color: scheme.errorContainer,
        borderRadius: BorderRadius.circular(AppRadius.sm),
      ),
      child: Text(
        message,
        style: AppTypography.bodyMedium.copyWith(
          color: scheme.onErrorContainer,
        ),
      ),
    );
  }
}

class OwnerInfoBanner extends StatelessWidget {
  const OwnerInfoBanner({super.key, required this.message, this.icon});

  final String message;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.sm),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(AppRadius.sm),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 18, color: scheme.onSurfaceVariant),
            const SizedBox(width: AppSpacing.sm),
          ],
          Expanded(
            child: Text(
              message,
              style: AppTypography.bodyMedium.copyWith(
                color: scheme.onSurfaceVariant,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
