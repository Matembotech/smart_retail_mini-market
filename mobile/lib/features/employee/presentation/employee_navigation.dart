import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../auth/application/permission_providers.dart';
import '../../auth/domain/auth_models.dart';

/// Descriptor for a single bottom navigation destination in the Employee app.
@immutable
class EmployeeNavItem {
  const EmployeeNavItem({
    required this.id,
    required this.label,
    required this.icon,
    required this.route,
    required this.requiredPermission,
  });

  final String id;
  final String label;
  final IconData icon;
  final String route;
  final PermissionCode requiredPermission;
}

/// All candidate employee navigation items mapped strictly to backend
/// [PermissionCode] identifiers.
const List<EmployeeNavItem> employeeNavCatalog = <EmployeeNavItem>[
  EmployeeNavItem(
    id: 'pos',
    label: 'POS',
    icon: Symbols.point_of_sale,
    route: AppRoutes.posCheckout,
    requiredPermission: PermissionCode.processPosSales,
  ),
  EmployeeNavItem(
    id: 'products',
    label: 'Products',
    icon: Symbols.inventory_2,
    route: AppRoutes.employeeProducts,
    requiredPermission: PermissionCode.viewProducts,
  ),
  EmployeeNavItem(
    id: 'inventory',
    label: 'Inventory',
    icon: Symbols.warehouse,
    route: AppRoutes.employeeInventory,
    requiredPermission: PermissionCode.viewInventory,
  ),
  EmployeeNavItem(
    id: 'reports',
    label: 'Reports',
    icon: Symbols.assessment,
    route: AppRoutes.employeeReports,
    requiredPermission: PermissionCode.viewDashboardReports,
  ),
  EmployeeNavItem(
    id: 'expenses',
    label: 'Expenses',
    icon: Symbols.receipt_long,
    route: AppRoutes.employeeExpenses,
    requiredPermission: PermissionCode.viewRecordExpenses,
  ),
];

/// Returns only the navigation items the authenticated user is allowed to see.
List<EmployeeNavItem> buildEmployeeNavItems(PermissionState permissions) {
  return employeeNavCatalog
      .where((item) => permissions.hasPermission(item.requiredPermission))
      .toList(growable: false);
}

/// Returns the default landing route for an employee based on their current
/// synchronized permissions.
String firstAllowedEmployeeRoute(PermissionState permissions) {
  final items = buildEmployeeNavItems(permissions);
  if (items.isEmpty) {
    return AppRoutes.noPermissions;
  }
  return items.first.route;
}

/// Dynamic bottom navigation bar for employee users.
///
/// Automatically renders only the destinations matching the employee's live
/// permissions (1 to 5 items). Renders nothing when the employee has zero
/// assigned permissions.
class EmployeeBottomNavigation extends ConsumerWidget {
  const EmployeeBottomNavigation({super.key, required this.currentRoute});

  final String currentRoute;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final permissions = ref.watch(permissionControllerProvider);
    final items = buildEmployeeNavItems(permissions);
    if (items.isEmpty) {
      return const SizedBox.shrink();
    }

    final scheme = Theme.of(context).colorScheme;
    return SafeArea(
      top: false,
      child: Container(
        decoration: BoxDecoration(
          color: scheme.surfaceContainerLowest,
          border: Border(top: BorderSide(color: scheme.outlineVariant)),
        ),
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.xs,
          vertical: AppSpacing.xs,
        ),
        child: Row(
          children: items
              .map((item) {
                final selected =
                    currentRoute == item.route ||
                    (item.route == AppRoutes.posCheckout &&
                        currentRoute.startsWith('/pos'));
                final color = selected
                    ? scheme.primary
                    : scheme.onSurfaceVariant;
                return Expanded(
                  child: InkWell(
                    borderRadius: BorderRadius.circular(AppRadius.md),
                    onTap: () {
                      if (!selected) {
                        context.go(item.route);
                      }
                    },
                    child: SizedBox(
                      height: 56,
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: AppSpacing.sm,
                              vertical: 2,
                            ),
                            decoration: selected
                                ? BoxDecoration(
                                    color: scheme.primaryContainer,
                                    borderRadius: BorderRadius.circular(
                                      AppRadius.full,
                                    ),
                                  )
                                : null,
                            child: Icon(
                              item.icon,
                              color: color,
                              size: 22,
                              fill: selected ? 1 : 0,
                            ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            item.label,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: AppTypography.labelSmall.copyWith(
                              color: color,
                              fontWeight: selected
                                  ? FontWeight.w600
                                  : FontWeight.w500,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              })
              .toList(growable: false),
        ),
      ),
    );
  }
}
