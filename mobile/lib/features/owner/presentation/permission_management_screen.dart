import 'package:material_symbols_icons/symbols.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_colors.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/widgets/app_button.dart';
import 'owner_navigation.dart';
import '../../auth/domain/auth_models.dart';
import '../data/owner_repository.dart';

class PermissionManagementScreen extends ConsumerStatefulWidget {
  const PermissionManagementScreen({super.key, this.employee});

  final AppUser? employee;

  @override
  ConsumerState<PermissionManagementScreen> createState() =>
      _PermissionManagementScreenState();
}

class _PermissionManagementScreenState
    extends ConsumerState<PermissionManagementScreen> {
  static const _groups = <_PermissionGroup>[
    _PermissionGroup('POS & Sales', [
      _Permission('Process POS Sales', 'process_pos_sales', true),
      _Permission('Apply Discounts', 'apply_discount', true, sensitive: true),
      _Permission(
        'Void or Refund Sale',
        'void_refund_sale',
        false,
        sensitive: true,
      ),
    ]),
    _PermissionGroup('Products & Inventory', [
      _Permission('View Products', 'view_products', true),
      _Permission(
        'Manage Products & Prices',
        'manage_products_prices',
        false,
        sensitive: true,
      ),
      _Permission('View Inventory', 'view_inventory', true),
      _Permission('Receive Purchases', 'receive_purchases', true),
      _Permission('Adjust Stock', 'adjust_stock', false),
    ]),
    _PermissionGroup('Reports & Expenses', [
      _Permission('View Dashboard Reports', 'view_dashboard_reports', true),
      _Permission('View & Record Expenses', 'view_record_expenses', false),
    ]),
  ];

  late final Map<String, bool> _values = {
    for (final group in _groups)
      for (final permission in group.permissions)
        permission.key: permission.enabled,
  };
  late bool _active = widget.employee?.isActive ?? true;

  @override
  void initState() {
    super.initState();
    final employee = widget.employee;
    if (employee != null) {
      for (final key in _values.keys) {
        _values[key] = employee.permissions.any(
          (permission) => permission.wireValue == key,
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: OwnerPageHeader(
        title: widget.employee?.fullName ?? 'Employee',
        subtitle: widget.employee?.username ?? 'Employee permissions',
        dark: true,
        backRoute: AppRoutes.employeeDirectory,
      ),
      bottomNavigationBar: SafeArea(
        top: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 390),
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.pageMargin),
              child: AppButton(
                label: 'Save Permissions',
                onPressed: _savePermissions,
              ),
            ),
          ),
        ),
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: ListView(
            padding: const EdgeInsets.all(AppSpacing.pageMargin),
            children: [
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.sm,
                    vertical: AppSpacing.xs,
                  ),
                  decoration: BoxDecoration(
                    color: _active
                        ? AppColors.successContainer
                        : scheme.errorContainer,
                    borderRadius: BorderRadius.circular(AppRadius.full),
                  ),
                  child: Text(
                    _active ? 'Active' : 'Inactive',
                    style: AppTypography.labelSmall.copyWith(
                      color: _active
                          ? AppColors.onSuccessContainer
                          : scheme.onErrorContainer,
                    ),
                  ),
                ),
              ),
              const SizedBox(height: AppSpacing.md),
              Row(
                children: [
                  Expanded(
                    child: _AccountAction(
                      icon: Symbols.lock_reset,
                      label: 'Reset Pass',
                      onTap: _showTemporaryPassword,
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: _AccountAction(
                      icon: _active ? Symbols.person_off : Symbols.person,
                      label: _active ? 'Deactivate' : 'Activate',
                      onTap: _confirmAccountStatus,
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: _AccountAction(
                      icon: Symbols.history,
                      label: 'Activity',
                      onTap: _showActivity,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.section),
              for (final group in _groups) ...[
                Text(
                  group.title,
                  style: AppTypography.titleMedium.copyWith(
                    color: scheme.onSurface,
                  ),
                ),
                const SizedBox(height: AppSpacing.sm),
                Card(
                  child: Column(
                    children: [
                      for (
                        var index = 0;
                        index < group.permissions.length;
                        index++
                      ) ...[
                        _PermissionTile(
                          permission: group.permissions[index],
                          value: _values[group.permissions[index].key] ?? false,
                          onChanged: (value) => setState(
                            () => _values[group.permissions[index].key] = value,
                          ),
                        ),
                        if (index < group.permissions.length - 1)
                          const Divider(height: 1),
                      ],
                    ],
                  ),
                ),
                const SizedBox(height: AppSpacing.lg),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _savePermissions() async {
    final employee = widget.employee;
    if (employee == null) return;
    try {
      final permissions = _values.entries
          .where((entry) => entry.value)
          .map((entry) => entry.key)
          .toList();
      await ref
          .read(ownerRepositoryProvider)
          .setPermissions(employee.id, permissions);
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('Permissions saved.')));
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(error.toString())));
    }
  }

  Future<void> _setAccountStatus(bool isActive) async {
    final employee = widget.employee;
    if (employee == null) return;
    try {
      await ref
          .read(ownerRepositoryProvider)
          .updateEmployee(employee.id, isActive: isActive);
      if (!mounted) return;
      setState(() => _active = isActive);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            isActive ? 'Account activated.' : 'Account deactivated.',
          ),
        ),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(error.toString())));
    }
  }

  Future<void> _showTemporaryPassword() async {
    final employee = widget.employee;
    var temporaryPassword = 'Unavailable';
    var deliveryNote = '';
    if (employee != null) {
      try {
        final result = await ref
            .read(ownerRepositoryProvider)
            .resetPassword(employee.id);
        temporaryPassword =
            result['temporary_password']?.toString() ?? 'Unavailable';
        final notification = result['credentials_notification'];
        if (notification is Map) {
          final channel = notification['channel']?.toString();
          final recipient = notification['recipient_email']?.toString();
          final mode = notification['delivery_mode']?.toString();
          if (channel == 'email') {
            final target = recipient == null || recipient.isEmpty
                ? 'the employee'
                : recipient;
            deliveryNote = mode == 'smtp'
                ? 'Login details emailed to $target.'
                : 'Login details queued in the email outbox for $target. Configure SMTP to send external email.';
          } else if (channel == 'in_app') {
            deliveryNote = 'No email on file: login details saved as an in-app notification.';
          }
        }
      } catch (error) {
        if (!mounted) return;
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
        return;
      }
    }
    if (!mounted) return;
    _showPanel(
      title: 'One-time temporary password',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            'Sensitive · Share securely',
            style: AppTypography.labelMedium.copyWith(
              color: AppColors.onWarningContainer,
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          Text(
            'Shown once after reset. The employee will be required to set a new password at next sign-in.',
            style: AppTypography.bodyMedium,
          ),
          if (deliveryNote.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.sm),
            Text(deliveryNote, style: AppTypography.bodyMedium),
          ],
          const SizedBox(height: AppSpacing.md),
          Container(
            padding: const EdgeInsets.all(AppSpacing.sm),
            decoration: BoxDecoration(
              color: Theme.of(context).colorScheme.surfaceContainerLow,
              borderRadius: BorderRadius.circular(AppRadius.sm),
            ),
            child: Text(
              temporaryPassword,
              textAlign: TextAlign.center,
              style: AppTypography.monoMedium,
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          AppButton(
            label: 'Done',
            onPressed: () => Navigator.of(context).pop(),
          ),
        ],
      ),
    );
  }

  void _confirmAccountStatus() {
    if (!_active) {
      _setAccountStatus(true);
      return;
    }
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(
          'Deactivate ${widget.employee?.fullName ?? 'employee'}?',
          style: AppTypography.headlineMedium.copyWith(
            color: Theme.of(context).colorScheme.error,
          ),
        ),
        content: const Text(
          'Deactivation blocks sign-in immediately. All completed sales, receipts, and audit history remain preserved.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Cancel'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
              backgroundColor: Theme.of(context).colorScheme.error,
            ),
            onPressed: () {
              Navigator.of(context).pop();
              _setAccountStatus(false);
            },
            child: const Text('Deactivate'),
          ),
        ],
      ),
    );
  }

  Future<void> _showActivity() async {
    final employee = widget.employee;
    var activity = <Map<String, dynamic>>[];
    if (employee != null) {
      try {
        activity = await ref
            .read(ownerRepositoryProvider)
            .employeeActivity(employee.id);
      } catch (error) {
        if (!mounted) return;
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
        return;
      }
    }
    _showPanel(
      title: 'Employee Activity',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (activity.isEmpty)
            const Text('No activity recorded.')
          else
            for (var index = 0; index < activity.length; index++) ...[
              if (index > 0) const Divider(height: AppSpacing.section),
              _ActivityItem(
                title: activity[index]['action']?.toString() ?? 'Activity',
                date: activity[index]['created_at']?.toString() ?? '-',
              ),
            ],
        ],
      ),
    );
  }

  void _showPanel({required String title, required Widget child}) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (context) => SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 390),
            child: Padding(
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
                            color: Theme.of(context).colorScheme.onSurface,
                          ),
                        ),
                      ),
                      IconButton(
                        tooltip: 'Close',
                        onPressed: () => Navigator.of(context).pop(),
                        icon: const Icon(Symbols.close),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.md),
                  child,
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _PermissionGroup {
  const _PermissionGroup(this.title, this.permissions);

  final String title;
  final List<_Permission> permissions;
}

class _Permission {
  const _Permission(
    this.title,
    this.key,
    this.enabled, {
    this.sensitive = false,
  });

  final String title;
  final String key;
  final bool enabled;
  final bool sensitive;
}

class _PermissionTile extends StatelessWidget {
  const _PermissionTile({
    required this.permission,
    required this.value,
    required this.onChanged,
  });

  final _Permission permission;
  final bool value;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.md,
        vertical: AppSpacing.sm,
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: AppSpacing.sm,
                  runSpacing: AppSpacing.xs,
                  children: [
                    Text(
                      permission.title,
                      style: AppTypography.titleMedium.copyWith(
                        color: scheme.onSurface,
                      ),
                    ),
                    if (permission.sensitive)
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: AppSpacing.sm,
                          vertical: AppSpacing.xs,
                        ),
                        decoration: BoxDecoration(
                          color: AppColors.warningContainer,
                          borderRadius: BorderRadius.circular(AppRadius.full),
                        ),
                        child: Text(
                          'Sensitive',
                          style: AppTypography.labelSmall.copyWith(
                            color: AppColors.onWarningContainer,
                          ),
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: AppSpacing.xs),
                Text(
                  permission.key,
                  style: AppTypography.monoSmall.copyWith(
                    color: scheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          Switch.adaptive(value: value, onChanged: onChanged),
        ],
      ),
    );
  }
}

class _AccountAction extends StatelessWidget {
  const _AccountAction({
    required this.icon,
    required this.label,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        child: Padding(
          padding: const EdgeInsets.symmetric(
            vertical: AppSpacing.md,
            horizontal: AppSpacing.xs,
          ),
          child: Column(
            children: [
              Icon(icon, color: scheme.primary),
              const SizedBox(height: AppSpacing.xs),
              Text(
                label,
                textAlign: TextAlign.center,
                style: AppTypography.labelSmall.copyWith(
                  color: scheme.onSurface,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ActivityItem extends StatelessWidget {
  const _ActivityItem({required this.title, required this.date});

  final String title;
  final String date;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title, style: AppTypography.titleMedium),
        Text(
          date,
          style: AppTypography.bodyMedium.copyWith(
            color: scheme.onSurfaceVariant,
          ),
        ),
      ],
    );
  }
}
