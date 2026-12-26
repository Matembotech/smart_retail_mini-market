import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/utils/date_formatter.dart';
import '../../../core/widgets/feedback_views.dart';
import '../../auth/application/permission_providers.dart';
import '../application/notification_providers.dart';
import '../data/notification_models.dart';

/// Reusable bell button with a live unread badge for app bars.
class NotificationBellButton extends ConsumerWidget {
  const NotificationBellButton({super.key, this.color});

  final Color? color;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final unread = ref.watch(
      notificationControllerProvider.select((s) => s.unreadCount),
    );
    final scheme = Theme.of(context).colorScheme;
    return IconButton(
      tooltip: 'Notifications',
      onPressed: () => context.push(AppRoutes.notifications),
      icon: Stack(
        clipBehavior: Clip.none,
        children: [
          Icon(Symbols.notifications, color: color),
          if (unread > 0)
            Positioned(
              right: -4,
              top: -4,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
                constraints: const BoxConstraints(minWidth: 16, minHeight: 16),
                decoration: BoxDecoration(
                  color: scheme.error,
                  borderRadius: BorderRadius.circular(AppRadius.full),
                ),
                child: Text(
                  unread > 99 ? '99+' : '$unread',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: scheme.onError,
                    fontSize: 10,
                    fontWeight: FontWeight.w700,
                    height: 1.2,
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// In-app notifications inbox scoped to the authenticated user.
class NotificationsScreen extends ConsumerStatefulWidget {
  const NotificationsScreen({super.key});

  @override
  ConsumerState<NotificationsScreen> createState() =>
      _NotificationsScreenState();
}

class _NotificationsScreenState extends ConsumerState<NotificationsScreen> {
  @override
  void initState() {
    super.initState();
    Future.microtask(
      () => ref
          .read(notificationControllerProvider.notifier)
          .refresh(force: true),
    );
  }

  Future<void> _openNotification(AppNotification item) async {
    await ref.read(notificationControllerProvider.notifier).markAsRead(item);
    if (item.isPermissionUpdate && mounted) {
      await ref
          .read(permissionControllerProvider.notifier)
          .refresh(force: true);
    }
    if (!mounted) return;
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(item.subject),
        content: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(item.body, style: AppTypography.bodyMedium),
              const SizedBox(height: AppSpacing.md),
              Text(
                DateFormatter.dateTime(item.createdAt),
                style: AppTypography.labelSmall.copyWith(
                  color: Theme.of(dialogContext).colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(),
            child: const Text('Close'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final state = ref.watch(notificationControllerProvider);

    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: AppBar(
        title: const Text('Notifications'),
        actions: [
          if (state.unreadCount > 0)
            TextButton(
              onPressed: () => ref
                  .read(notificationControllerProvider.notifier)
                  .markAllAsRead(),
              child: const Text('Mark all read'),
            ),
          IconButton(
            tooltip: 'Refresh',
            onPressed: state.isLoading
                ? null
                : () => ref
                      .read(notificationControllerProvider.notifier)
                      .refresh(force: true),
            icon: const Icon(Symbols.refresh),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: state.isLoading && state.items.isEmpty
              ? const AppLoadingView(message: 'Loading notifications...')
              : state.errorMessage != null && state.items.isEmpty
              ? AppErrorView(
                  message: state.errorMessage!,
                  onRetry: () => ref
                      .read(notificationControllerProvider.notifier)
                      .refresh(force: true),
                )
              : state.items.isEmpty
              ? const AppEmptyView(
                  icon: Symbols.notifications_none,
                  title: 'No notifications yet',
                  message: 'Updates about your account, password, and permissions from the business owner will appear here.',
                )
              : RefreshIndicator(
                  onRefresh: () => ref
                      .read(notificationControllerProvider.notifier)
                      .refresh(force: true),
                  child: ListView.separated(
                    padding: const EdgeInsets.all(AppSpacing.pageMargin),
                    itemCount: state.items.length,
                    separatorBuilder: (_, _) =>
                        const SizedBox(height: AppSpacing.sm),
                    itemBuilder: (context, index) {
                      final item = state.items[index];
                      return _NotificationCard(
                        item: item,
                        onTap: () => _openNotification(item),
                      );
                    },
                  ),
                ),
        ),
      ),
    );
  }
}

class _NotificationCard extends StatelessWidget {
  const _NotificationCard({required this.item, required this.onTap});

  final AppNotification item;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final unread = item.isUnread;
    return Card(
      margin: EdgeInsets.zero,
      color: unread ? scheme.primaryContainer.withValues(alpha: 0.35) : null,
      child: InkWell(
        borderRadius: BorderRadius.circular(AppRadius.lg),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.md),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              CircleAvatar(
                radius: 20,
                backgroundColor: unread
                    ? scheme.primary
                    : scheme.surfaceContainerLow,
                foregroundColor: unread
                    ? scheme.onPrimary
                    : scheme.onSurfaceVariant,
                child: Icon(
                  item.isPermissionUpdate
                      ? Symbols.admin_panel_settings
                      : Symbols.notifications,
                  size: 20,
                ),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            item.subject,
                            style: AppTypography.titleMedium.copyWith(
                              color: scheme.onSurface,
                              fontWeight: unread
                                  ? FontWeight.w700
                                  : FontWeight.w500,
                            ),
                          ),
                        ),
                        if (unread)
                          Container(
                            width: 8,
                            height: 8,
                            decoration: BoxDecoration(
                              color: scheme.primary,
                              shape: BoxShape.circle,
                            ),
                          ),
                      ],
                    ),
                    const SizedBox(height: AppSpacing.xs),
                    Text(
                      item.body,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.xs),
                    Text(
                      DateFormatter.dateTime(item.createdAt),
                      style: AppTypography.labelSmall.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
