import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';

class OwnerBottomNavigation extends StatelessWidget {
  const OwnerBottomNavigation({super.key, required this.selectedIndex});

  final int selectedIndex;

  static const _items = <({IconData icon, String label, String route})>[
    (icon: Symbols.home, label: 'Home', route: AppRoutes.ownerDashboard),
    (
      icon: Symbols.group,
      label: 'Employees',
      route: AppRoutes.employeeDirectory,
    ),
    (icon: Symbols.point_of_sale, label: 'POS', route: AppRoutes.posCheckout),
    (icon: Symbols.more_horiz, label: 'More', route: AppRoutes.ownerMore),
  ];

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return SafeArea(
      top: false,
      child: Container(
        decoration: BoxDecoration(
          color: scheme.surfaceContainerLowest,
          border: Border(top: BorderSide(color: scheme.outlineVariant)),
        ),
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.sm,
          vertical: AppSpacing.xs,
        ),
        child: Row(
          children: List.generate(_items.length, (index) {
            final item = _items[index];
            final selected = selectedIndex == index;
            final color = selected ? scheme.primary : scheme.onSurfaceVariant;
            return Expanded(
              child: InkWell(
                borderRadius: BorderRadius.circular(AppRadius.md),
                onTap: () => context.go(item.route),
                child: SizedBox(
                  height: 56,
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(item.icon, color: color, fill: selected ? 1 : 0),
                      const SizedBox(height: AppSpacing.xs),
                      Text(
                        item.label,
                        style: AppTypography.labelSmall.copyWith(color: color),
                      ),
                    ],
                  ),
                ),
              ),
            );
          }),
        ),
      ),
    );
  }
}

class OwnerPageHeader extends StatelessWidget implements PreferredSizeWidget {
  const OwnerPageHeader({
    super.key,
    required this.title,
    this.subtitle,
    this.dark = false,
    this.backRoute = AppRoutes.ownerDashboard,
  });

  final String title;
  final String? subtitle;
  final bool dark;
  final String backRoute;

  @override
  Size get preferredSize => const Size.fromHeight(64);

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final foreground = dark ? scheme.onPrimary : scheme.onSurface;
    return Container(
      color: dark ? scheme.primary : scheme.surfaceContainerLowest,
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.pageMargin),
      child: Row(
        children: [
          IconButton(
            tooltip: 'Back',
            onPressed: () => context.go(backRoute),
            icon: Icon(Symbols.chevron_left, color: foreground),
          ),
          const SizedBox(width: AppSpacing.xs),
          Expanded(
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: AppTypography.headlineMedium.copyWith(
                    color: foreground,
                  ),
                ),
                if (subtitle != null)
                  Text(
                    subtitle!,
                    style: AppTypography.labelSmall.copyWith(
                      color: dark
                          ? scheme.onPrimary.withValues(alpha: 0.75)
                          : scheme.onSurfaceVariant,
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
