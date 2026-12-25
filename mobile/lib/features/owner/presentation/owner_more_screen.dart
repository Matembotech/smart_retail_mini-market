import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import 'owner_navigation.dart';

class OwnerMoreScreen extends StatelessWidget {
  const OwnerMoreScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: const OwnerPageHeader(
        title: 'More',
        subtitle: 'Owner tools',
        backRoute: AppRoutes.ownerDashboard,
      ),
      bottomNavigationBar: const OwnerBottomNavigation(selectedIndex: 3),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: ListView(
            padding: const EdgeInsets.all(AppSpacing.pageMargin),
            children: [
              _SectionLabel('Purchasing & Stock'),
              const SizedBox(height: AppSpacing.sm),
              _ToolCard(
                icon: Symbols.shopping_cart,
                title: 'Purchase orders',
                subtitle: 'Order stock from suppliers and receive goods',
                onTap: () => context.go(AppRoutes.purchases),
              ),
              const SizedBox(height: AppSpacing.sm),
              _ToolCard(
                icon: Symbols.warehouse,
                title: 'Inventory',
                subtitle: 'Live stock balances, adjustments and history',
                onTap: () => context.go(AppRoutes.inventory),
              ),
              const SizedBox(height: AppSpacing.sm),
              _ToolCard(
                icon: Symbols.local_shipping,
                title: 'Suppliers',
                subtitle: 'Add and manage your suppliers',
                onTap: () => context.go(AppRoutes.suppliers),
              ),
              const SizedBox(height: AppSpacing.lg),
              _SectionLabel('Finance & Insights'),
              const SizedBox(height: AppSpacing.sm),
              _ToolCard(
                icon: Symbols.payments,
                title: 'Expenses',
                subtitle: 'Record operating costs and manage categories',
                onTap: () => context.go(AppRoutes.expenses),
              ),
              const SizedBox(height: AppSpacing.sm),
              _ToolCard(
                icon: Symbols.assessment,
                title: 'Monthly reports',
                subtitle: 'Generate and review monthly performance reports',
                onTap: () => context.go(AppRoutes.reports),
              ),
              const SizedBox(height: AppSpacing.lg),
              _SectionLabel('Team'),
              const SizedBox(height: AppSpacing.sm),
              _ToolCard(
                icon: Symbols.group,
                title: 'Employees',
                subtitle: 'Accounts, permissions and password resets',
                onTap: () => context.go(AppRoutes.employeeDirectory),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(left: AppSpacing.xs),
      child: Text(
        label.toUpperCase(),
        style: AppTypography.labelSmall.copyWith(
          color: scheme.onSurfaceVariant,
          letterSpacing: 0.8,
        ),
      ),
    );
  }
}

class _ToolCard extends StatelessWidget {
  const _ToolCard({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      margin: EdgeInsets.zero,
      child: InkWell(
        borderRadius: BorderRadius.circular(AppRadius.lg),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.md),
          child: Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: scheme.surfaceContainerLow,
                  borderRadius: BorderRadius.circular(AppRadius.md),
                ),
                child: Icon(icon, color: scheme.primary),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: AppTypography.titleMedium.copyWith(
                        color: scheme.onSurface,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      subtitle,
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
              Icon(Symbols.chevron_right, color: scheme.onSurfaceVariant),
            ],
          ),
        ),
      ),
    );
  }
}
