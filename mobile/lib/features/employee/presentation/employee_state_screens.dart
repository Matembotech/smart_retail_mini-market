import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_views.dart';
import '../../auth/application/auth_providers.dart';
import '../../auth/application/permission_providers.dart';
import '../../auth/domain/auth_models.dart';
import '../../notifications/presentation/notifications_screen.dart';
import 'employee_navigation.dart';

/// Shows an unobtrusive banner when permissions are being served from the
/// offline cache or the latest permission sync failed.
class EmployeePermissionSyncBanner extends ConsumerWidget {
  const EmployeePermissionSyncBanner({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final permissions = ref.watch(permissionControllerProvider);
    if (permissions.sessionExpired) {
      return _BannerShell(
        icon: Symbols.lock_clock,
        message: 'Your session has expired. Sign in again to continue.',
        actionLabel: 'Sign in',
        onAction: () async {
          await ref.read(authControllerProvider.notifier).logout();
          if (context.mounted) context.go(AppRoutes.login);
        },
        isError: true,
      );
    }

    if (permissions.status == PermissionSyncStatus.error ||
        permissions.isFromCache) {
      final msg =
          permissions.errorMessage ??
          'Offline mode: showing your last synced permissions.';
      return _BannerShell(
        icon: Symbols.cloud_off,
        message: msg,
        actionLabel: 'Retry',
        onAction: () => ref
            .read(permissionControllerProvider.notifier)
            .refresh(force: true),
        isError: false,
      );
    }

    return const SizedBox.shrink();
  }
}

class _BannerShell extends StatelessWidget {
  const _BannerShell({
    required this.icon,
    required this.message,
    required this.actionLabel,
    required this.onAction,
    required this.isError,
  });

  final IconData icon;
  final String message;
  final String actionLabel;
  final VoidCallback onAction;
  final bool isError;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final bg = isError ? scheme.errorContainer : scheme.tertiaryContainer;
    final fg = isError ? scheme.onErrorContainer : scheme.onTertiaryContainer;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.md,
        vertical: AppSpacing.xs,
      ),
      color: bg,
      child: Row(
        children: [
          Icon(icon, size: 18, color: fg),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Text(
              message,
              style: AppTypography.labelSmall.copyWith(color: fg),
            ),
          ),
          TextButton(
            onPressed: onAction,
            child: Text(actionLabel, style: TextStyle(color: fg)),
          ),
        ],
      ),
    );
  }
}

/// Reusable widget-level guard that enforces a [PermissionCode] before
/// rendering [child].
class PermissionGuard extends ConsumerWidget {
  const PermissionGuard({
    super.key,
    required this.requiredPermission,
    required this.child,
    this.fallback,
  });

  final PermissionCode requiredPermission;
  final Widget child;
  final Widget? fallback;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final permissions = ref.watch(permissionControllerProvider);
    if (permissions.isLoading && !permissions.isAuthenticated) {
      return const AppLoadingView(message: 'Loading permissions...');
    }
    if (!permissions.hasPermission(requiredPermission)) {
      return fallback ??
          AccessDeniedView(
            message: 'You do not have permission to view this section. Ask the business owner if you need access.',
          );
    }
    return child;
  }
}

/// Reusable empty/blocked view shown when an employee tries to access a
/// restricted screen or feature.
class AccessDeniedView extends ConsumerWidget {
  const AccessDeniedView({
    super.key,
    this.title = 'Access denied',
    this.message = 'You do not have permission to access this screen. Contact your business owner if you need access.',
  });

  final String title;
  final String message;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    final permissions = ref.watch(permissionControllerProvider);
    final allowedRoute = firstAllowedEmployeeRoute(permissions);

    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 360),
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.xl),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Symbols.gpp_bad, size: 52, color: scheme.error),
              const SizedBox(height: AppSpacing.md),
              Text(
                title,
                textAlign: TextAlign.center,
                style: AppTypography.headlineMedium.copyWith(
                  color: scheme.onSurface,
                ),
              ),
              const SizedBox(height: AppSpacing.sm),
              Text(
                message,
                textAlign: TextAlign.center,
                style: AppTypography.bodyMedium.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: AppSpacing.lg),
              AppButton(
                label: 'Refresh permissions',
                icon: Symbols.refresh,
                onPressed: () => ref
                    .read(permissionControllerProvider.notifier)
                    .refresh(force: true),
              ),
              const SizedBox(height: AppSpacing.sm),
              AppButton(
                label: allowedRoute == AppRoutes.noPermissions
                    ? 'Sign out'
                    : 'Go to allowed screen',
                variant: AppButtonVariant.secondary,
                onPressed: () async {
                  if (allowedRoute == AppRoutes.noPermissions) {
                    await ref.read(authControllerProvider.notifier).logout();
                    if (context.mounted) context.go(AppRoutes.login);
                  } else {
                    context.go(allowedRoute);
                  }
                },
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Full-screen experience shown when an authenticated employee currently has
/// zero assigned permissions.
class NoPermissionsScreen extends ConsumerWidget {
  const NoPermissionsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    final auth = ref.watch(authControllerProvider).value;
    final permissions = ref.watch(permissionControllerProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Smart Retail POS'),
        actions: [
          const NotificationBellButton(),
          IconButton(
            tooltip: 'Refresh permissions',
            onPressed: permissions.isLoading
                ? null
                : () => ref
                      .read(permissionControllerProvider.notifier)
                      .refresh(force: true),
            icon: const Icon(Symbols.refresh),
          ),
          IconButton(
            tooltip: 'Sign out',
            onPressed: () async {
              await ref.read(authControllerProvider.notifier).logout();
              if (context.mounted) context.go(AppRoutes.login);
            },
            icon: const Icon(Symbols.logout),
          ),
        ],
      ),
      body: Column(
        children: [
          const EmployeePermissionSyncBanner(),
          Expanded(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 360),
                child: Padding(
                  padding: const EdgeInsets.all(AppSpacing.xl),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        Symbols.lock_person,
                        size: 56,
                        color: scheme.primary,
                      ),
                      const SizedBox(height: AppSpacing.md),
                      Text(
                        'No permissions assigned',
                        textAlign: TextAlign.center,
                        style: AppTypography.headlineMedium.copyWith(
                          color: scheme.onSurface,
                        ),
                      ),
                      const SizedBox(height: AppSpacing.sm),
                      Text(
                        'Hi ${auth?.user.displayName ?? 'there'}, your account currently has no assigned permissions. Please contact your business owner to grant access.',
                        textAlign: TextAlign.center,
                        style: AppTypography.bodyMedium.copyWith(
                          color: scheme.onSurfaceVariant,
                        ),
                      ),
                      const SizedBox(height: AppSpacing.lg),
                      AppButton(
                        label: permissions.isLoading
                            ? 'Checking...'
                            : 'Refresh permissions',
                        icon: Symbols.refresh,
                        onPressed: permissions.isLoading
                            ? null
                            : () => ref
                                  .read(permissionControllerProvider.notifier)
                                  .refresh(force: true),
                      ),
                      const SizedBox(height: AppSpacing.sm),
                      AppButton(
                        label: 'Sign out',
                        icon: Symbols.logout,
                        variant: AppButtonVariant.secondary,
                        onPressed: () async {
                          await ref
                              .read(authControllerProvider.notifier)
                              .logout();
                          if (context.mounted) context.go(AppRoutes.login);
                        },
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Full-screen access-denied route target.
class AccessDeniedScreen extends ConsumerWidget {
  const AccessDeniedScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final permissions = ref.watch(permissionControllerProvider);
    final isOwner = permissions.isOwner;
    return Scaffold(
      appBar: AppBar(title: const Text('Access denied')),
      body: Column(
        children: [
          if (!isOwner) const EmployeePermissionSyncBanner(),
          const Expanded(child: AccessDeniedView()),
        ],
      ),
      bottomNavigationBar: isOwner
          ? null
          : const EmployeeBottomNavigation(currentRoute: ''),
    );
  }
}
