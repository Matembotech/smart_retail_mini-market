import 'package:go_router/go_router.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import 'owner_navigation.dart';
import '../../auth/application/auth_providers.dart';
import '../../../core/utils/money_formatter.dart';
import '../data/owner_repository.dart';

class OwnerDashboardScreen extends ConsumerStatefulWidget {
  const OwnerDashboardScreen({super.key});

  @override
  ConsumerState<OwnerDashboardScreen> createState() =>
      _OwnerDashboardScreenState();
}

class _OwnerDashboardScreenState extends ConsumerState<OwnerDashboardScreen> {
  bool _showOfflineBanner = false;
  AsyncValue<Map<String, dynamic>> _dashboard = const AsyncValue.loading();

  @override
  void initState() {
    super.initState();
    Future.microtask(_loadDashboard);
  }

  Future<void> _loadDashboard() async {
    setState(() => _dashboard = const AsyncValue.loading());
    try {
      final data = await ref.read(ownerRepositoryProvider).dashboard();
      if (mounted) setState(() => _dashboard = AsyncValue.data(data));
    } catch (error, stack) {
      if (mounted) {
        setState(() => _dashboard = AsyncValue.error(error, stack));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final session = ref.watch(authControllerProvider).value;
    final dashboard = _dashboard;
    final dashboardValue = dashboard.value;
    final sales = dashboardValue?['sales'] is Map
        ? Map<String, dynamic>.from(dashboardValue!['sales'] as Map)
        : <String, dynamic>{};
    final inventory = dashboardValue?['inventory'] is Map
        ? Map<String, dynamic>.from(dashboardValue!['inventory'] as Map)
        : <String, dynamic>{};
    final lowStock = inventory['low_stock_count']?.toString() ?? '0';
    final netSales = sales['net_sales']?.toString() ?? '0';
    final completed = sales['completed_transactions']?.toString() ?? '0';
    final employeeActivity = dashboardValue?['employee_activity'] is List
        ? List<Map<String, dynamic>>.from(
            (dashboardValue!['employee_activity'] as List).map(
              (item) => Map<String, dynamic>.from(item as Map),
            ),
          )
        : <Map<String, dynamic>>[];
    return Scaffold(
      backgroundColor: scheme.surface,
      bottomNavigationBar: const OwnerBottomNavigation(selectedIndex: 0),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: Column(
            children: [
              Container(
                color: scheme.primary,
                padding: const EdgeInsets.fromLTRB(
                  AppSpacing.pageMargin,
                  AppSpacing.md,
                  AppSpacing.pageMargin,
                  AppSpacing.lg,
                ),
                child: SafeArea(
                  bottom: false,
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Good Morning,',
                              style: AppTypography.bodyMedium.copyWith(
                                color: scheme.onPrimary.withValues(alpha: 0.8),
                              ),
                            ),
                            Text(
                              session?.user.displayName ?? 'Owner',
                              style: AppTypography.headlineMedium.copyWith(
                                color: scheme.onPrimary,
                              ),
                            ),
                            Text(
                              'Owner',
                              style: AppTypography.labelSmall.copyWith(
                                color: scheme.onPrimary.withValues(alpha: 0.8),
                              ),
                            ),
                          ],
                        ),
                      ),
                      IconButton.filled(
                        tooltip: 'Toggle sync status',
                        onPressed: () => setState(
                          () => _showOfflineBanner = !_showOfflineBanner,
                        ),
                        style: IconButton.styleFrom(
                          backgroundColor: scheme.surfaceContainerLowest,
                          foregroundColor: scheme.primary,
                        ),
                        icon: Text(
                          session?.user.initials ?? 'OW',
                          style: AppTypography.titleMedium,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              if (_showOfflineBanner)
                Container(
                  color: scheme.tertiaryContainer,
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.pageMargin,
                    vertical: AppSpacing.sm,
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          dashboard.hasError
                              ? 'Unable to load live dashboard'
                              : 'Live dashboard',
                          style: AppTypography.labelMedium.copyWith(
                            color: scheme.onTertiaryContainer,
                          ),
                        ),
                      ),
                      TextButton(
                        onPressed: _loadDashboard,
                        child: const Text('Retry'),
                      ),
                    ],
                  ),
                ),
              Expanded(
                child: ListView(
                  padding: const EdgeInsets.all(AppSpacing.pageMargin),
                  children: [
                    _DashboardMetric(
                      icon: Symbols.shopping_bag,
                      value: dashboard.isLoading
                          ? 'Loading'
                          : MoneyFormatter.format(netSales),
                      label: 'Net Sales',
                      trailing: Symbols.trending_up,
                    ),
                    const SizedBox(height: AppSpacing.md),
                    _DashboardMetric(
                      icon: Symbols.shopping_cart,
                      value: dashboard.isLoading ? 'Loading' : completed,
                      label: 'Completed Sales',
                      trailing: Symbols.shopping_cart,
                    ),
                    const SizedBox(height: AppSpacing.md),
                    _DashboardMetric(
                      icon: Symbols.warning,
                      value: dashboard.isLoading ? 'Loading' : lowStock,
                      label: 'Low Stock Items',
                      trailing: Symbols.chevron_right,
                      warning: true,
                      onTap: () => context.go(AppRoutes.inventory),
                    ),
                    const SizedBox(height: AppSpacing.lg),
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            'Management',
                            style: AppTypography.titleLarge.copyWith(
                              color: scheme.onSurface,
                            ),
                          ),
                        ),
                        TextButton(
                          onPressed: () => context.go(AppRoutes.ownerMore),
                          child: const Text('All tools →'),
                        ),
                      ],
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    GridView.count(
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      crossAxisCount: 2,
                      mainAxisSpacing: AppSpacing.sm,
                      crossAxisSpacing: AppSpacing.sm,
                      childAspectRatio: 1.8,
                      children: [
                        _QuickAction(
                          icon: Symbols.warehouse,
                          label: 'Inventory',
                          onTap: () => context.go(AppRoutes.inventory),
                        ),
                        _QuickAction(
                          icon: Symbols.shopping_cart,
                          label: 'Purchase orders',
                          onTap: () => context.go(AppRoutes.purchases),
                        ),
                        _QuickAction(
                          icon: Symbols.local_shipping,
                          label: 'Suppliers',
                          onTap: () => context.go(AppRoutes.suppliers),
                        ),
                        _QuickAction(
                          icon: Symbols.payments,
                          label: 'Expenses',
                          onTap: () => context.go(AppRoutes.expenses),
                        ),
                        _QuickAction(
                          icon: Symbols.assessment,
                          label: 'Monthly reports',
                          onTap: () => context.go(AppRoutes.reports),
                        ),
                        _QuickAction(
                          icon: Symbols.grid_view,
                          label: 'More tools',
                          onTap: () => context.go(AppRoutes.ownerMore),
                        ),
                      ],
                    ),
                    const SizedBox(height: AppSpacing.lg),
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            'Recent Activity',
                            style: AppTypography.titleLarge.copyWith(
                              color: scheme.onSurface,
                            ),
                          ),
                        ),
                        TextButton(
                          onPressed: () =>
                              context.go(AppRoutes.employeeDirectory),
                          child: const Text('View All →'),
                        ),
                      ],
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    Card(
                      child: Column(
                        children: [
                          if (employeeActivity.isEmpty)
                            const _ActivityRow(
                              icon: Symbols.receipt_long,
                              title: 'No employee sales activity',
                              subtitle: 'Activity appears after sales',
                            )
                          else
                            for (
                              var index = 0;
                              index < employeeActivity.length;
                              index++
                            ) ...[
                              if (index > 0) const Divider(height: 1),
                              _ActivityRow(
                                icon: Symbols.person,
                                title:
                                    '${employeeActivity[index]['employee_name'] ?? 'Employee'} · ${employeeActivity[index]['sales_count'] ?? 0} sales',
                                subtitle:
                                    'Net ${MoneyFormatter.format(employeeActivity[index]['net_sales'])}',
                              ),
                            ],
                        ],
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

class _DashboardMetric extends StatelessWidget {
  const _DashboardMetric({
    required this.icon,
    required this.value,
    required this.label,
    required this.trailing,
    this.warning = false,
    this.onTap,
  });

  final IconData icon;
  final String value;
  final String label;
  final IconData trailing;
  final bool warning;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      color: scheme.primary,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.lg),
          child: Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: warning ? scheme.tertiary : scheme.primaryContainer,
                  borderRadius: BorderRadius.circular(AppRadius.md),
                ),
                child: Icon(
                  icon,
                  color: warning ? scheme.onTertiary : scheme.onPrimary,
                ),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      value,
                      style: AppTypography.headlineLarge.copyWith(
                        color: scheme.onPrimary,
                      ),
                    ),
                    Text(
                      label,
                      style: AppTypography.labelMedium.copyWith(
                        color: scheme.onPrimary.withValues(alpha: 0.8),
                      ),
                    ),
                  ],
                ),
              ),
              Icon(
                trailing,
                color: warning ? scheme.tertiary : scheme.onPrimary,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _QuickAction extends StatelessWidget {
  const _QuickAction({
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
      margin: EdgeInsets.zero,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.md),
          child: Row(
            children: [
              Container(
                width: 36,
                height: 36,
                decoration: BoxDecoration(
                  color: scheme.surfaceContainerLow,
                  borderRadius: BorderRadius.circular(AppRadius.md),
                ),
                child: Icon(icon, size: 20, color: scheme.primary),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Text(
                  label,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: AppTypography.labelLarge.copyWith(
                    color: scheme.onSurface,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ActivityRow extends StatelessWidget {
  const _ActivityRow({
    required this.icon,
    required this.title,
    required this.subtitle,
  });

  final IconData icon;
  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.lg,
        vertical: AppSpacing.md,
      ),
      child: Row(
        children: [
          Container(
            width: 36,
            height: 36,
            decoration: BoxDecoration(
              color: scheme.surfaceContainerLow,
              borderRadius: BorderRadius.circular(AppRadius.md),
            ),
            child: Icon(icon, size: 20, color: scheme.primary),
          ),
          const SizedBox(width: AppSpacing.md),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: AppTypography.titleMedium),
                Text(
                  subtitle,
                  style: AppTypography.bodyMedium.copyWith(
                    color: scheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
