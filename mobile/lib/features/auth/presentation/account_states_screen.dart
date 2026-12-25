import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_colors.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/widgets/app_button.dart';

class AccountStatesScreen extends StatelessWidget {
  const AccountStatesScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      backgroundColor: scheme.surfaceContainerLowest,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 390),
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.pageMargin),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  _AccountStateCard(
                    icon: Symbols.error,
                    title: 'Session Expired',
                    message: 'Please login again to continue.',
                    background: scheme.errorContainer,
                    foreground: scheme.onErrorContainer,
                    iconColor: scheme.error,
                    button: AppButton(
                      label: 'Login Again',
                      expand: true,
                      onPressed: () => context.go(AppRoutes.login),
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),
                  _AccountStateCard(
                    icon: Symbols.account_circle,
                    title: 'Account Deactivated',
                    message:
                        'Your account has been deactivated. Contact the owner.',
                    background: scheme.surfaceContainerLow,
                    foreground: scheme.onSurface,
                    iconColor: scheme.onSurfaceVariant,
                    outlined: true,
                    button: AppButton(
                      label: 'Contact Owner',
                      variant: AppButtonVariant.secondary,
                      onPressed: () => ScaffoldMessenger.of(context)
                          .showSnackBar(
                            const SnackBar(
                              content: Text('Please contact your store owner.'),
                            ),
                          ),
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),
                  _AccountStateCard(
                    icon: Symbols.warning,
                    title: 'Permission Denied',
                    message:
                        'You don’t have permission to access this feature.',
                    background: AppColors.warningContainer,
                    foreground: AppColors.onWarningContainer,
                    iconColor: AppColors.warning,
                    button: AppButton(
                      label: 'OK',
                      variant: AppButtonVariant.secondary,
                      onPressed: () => context.go(AppRoutes.login),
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

class _AccountStateCard extends StatelessWidget {
  const _AccountStateCard({
    required this.icon,
    required this.title,
    required this.message,
    required this.background,
    required this.foreground,
    required this.iconColor,
    required this.button,
    this.outlined = false,
  });

  final IconData icon;
  final String title;
  final String message;
  final Color background;
  final Color foreground;
  final Color iconColor;
  final Widget button;
  final bool outlined;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: outlined ? Border.all(color: scheme.outlineVariant) : null,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, size: 28, color: iconColor, fill: 1),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: AppTypography.titleMedium.copyWith(
                        color: foreground,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.xs),
                    Text(
                      message,
                      style: AppTypography.bodyMedium.copyWith(
                        color: foreground,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          button,
        ],
      ),
    );
  }
}
