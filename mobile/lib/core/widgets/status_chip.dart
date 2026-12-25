import 'package:material_ui/material_ui.dart';

import '../design/app_semantic_colors.dart';
import '../design/app_spacing.dart';

enum AppStatusTone { neutral, info, success, warning, error }

/// Compact pill for payment, sync, stock and account statuses.
class StatusChip extends StatelessWidget {
  const StatusChip({
    super.key,
    required this.label,
    this.tone = AppStatusTone.neutral,
    this.icon,
  });

  final String label;
  final AppStatusTone tone;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final semantics = context.semanticColors;
    final (background, foreground) = switch (tone) {
      AppStatusTone.neutral => (
        scheme.surfaceContainer,
        scheme.onSurfaceVariant,
      ),
      AppStatusTone.info => (
        scheme.secondaryContainer,
        scheme.onSecondaryContainer,
      ),
      AppStatusTone.success => (
        semantics.successContainer,
        semantics.onSuccessContainer,
      ),
      AppStatusTone.warning => (
        semantics.warningContainer,
        semantics.onWarningContainer,
      ),
      AppStatusTone.error => (scheme.errorContainer, scheme.onErrorContainer),
    };

    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.sm,
        vertical: AppSpacing.xs,
      ),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(AppRadius.full),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 14, color: foreground),
            const SizedBox(width: AppSpacing.xs),
          ],
          Text(
            label,
            style: Theme.of(context).textTheme.labelMedium
                ?.copyWith(color: foreground),
          ),
        ],
      ),
    );
  }
}
