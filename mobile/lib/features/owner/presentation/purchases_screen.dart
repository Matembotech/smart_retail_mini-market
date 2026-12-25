import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/utils/date_formatter.dart';
import '../../../core/utils/money_formatter.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_views.dart';
import '../../../core/widgets/status_chip.dart';
import '../../auth/application/permission_providers.dart';
import '../../employee/presentation/employee_navigation.dart';
import '../../employee/presentation/employee_state_screens.dart';
import '../data/owner_models.dart';
import '../data/owner_repository.dart';
import 'owner_navigation.dart';
import 'owner_widgets.dart';

class PurchasesScreen extends ConsumerStatefulWidget {
  const PurchasesScreen({super.key, this.employeeMode = false});

  final bool employeeMode;

  @override
  ConsumerState<PurchasesScreen> createState() => _PurchasesScreenState();
}

class _PurchasesScreenState extends ConsumerState<PurchasesScreen> {
  AsyncValue<List<Purchase>> _purchases = const AsyncValue.loading();
  String? _cancellingId;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    setState(() => _purchases = const AsyncValue.loading());
    try {
      final purchases = await ref.read(ownerRepositoryProvider).purchases();
      if (mounted) setState(() => _purchases = AsyncValue.data(purchases));
    } catch (error, stack) {
      if (mounted) setState(() => _purchases = AsyncValue.error(error, stack));
    }
  }

  Future<void> _cancelPurchase(Purchase purchase) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Cancel purchase order?'),
        content: Text(
          '${purchase.purchaseNumber} will be cancelled. This cannot be undone.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Keep order'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
              backgroundColor: Theme.of(dialogContext).colorScheme.error,
            ),
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Cancel order'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _cancellingId = purchase.id);
    try {
      await ref.read(ownerRepositoryProvider).cancelPurchase(purchase.id);
      if (!mounted) return;
      showOwnerSnackBar(context, 'Purchase order cancelled.');
      await _load();
    } catch (error) {
      if (!mounted) return;
      showOwnerSnackBar(context, error.toString());
    } finally {
      if (mounted) setState(() => _cancellingId = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final canReceive = ref.watch(permissionControllerProvider).canReceivePurchases;
    final purchases = _purchases.value ?? const <Purchase>[];
    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: widget.employeeMode
          ? AppBar(
              title: const Text('Purchase orders'),
              leading: IconButton(
                tooltip: 'Back',
                onPressed: () => context.go(AppRoutes.employeeInventory),
                icon: const Icon(Symbols.arrow_back),
              ),
              actions: [
                IconButton(
                  tooltip: 'Refresh',
                  onPressed: () async {
                    await ref
                        .read(permissionControllerProvider.notifier)
                        .refresh(force: true);
                    await _load();
                  },
                  icon: const Icon(Symbols.refresh),
                ),
              ],
            )
          : OwnerPageHeader(
              title: 'Purchase orders',
              subtitle: _purchases.hasValue
                  ? '${purchases.length} orders'
                  : 'Purchasing',
              backRoute: AppRoutes.ownerMore,
            ),
      body: Column(
        children: [
          if (widget.employeeMode) const EmployeePermissionSyncBanner(),
          Expanded(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 390),
                child: Column(
                  children: [
                    if (canReceive && !widget.employeeMode)
                      Padding(
                        padding: const EdgeInsets.fromLTRB(
                          AppSpacing.pageMargin,
                          AppSpacing.lg,
                          AppSpacing.pageMargin,
                          AppSpacing.md,
                        ),
                        child: AppButton(
                          label: 'New purchase order',
                          icon: Symbols.add,
                          onPressed: () => context.go(AppRoutes.createPurchase),
                        ),
                      ),
                    Expanded(
                      child: _purchases.when(
                        loading: () => const AppLoadingView(),
                        error: (error, _) => AppErrorView(
                          message: error.toString(),
                          onRetry: _load,
                        ),
                        data: (items) {
                          if (items.isEmpty) {
                            return const AppEmptyView(
                              icon: Symbols.shopping_cart,
                              title: 'No purchase orders yet',
                              message:
                                  'Create a purchase order for a supplier, then receive the goods to update stock.',
                            );
                          }
                          return RefreshIndicator(
                            onRefresh: _load,
                            child: ListView.separated(
                              padding: const EdgeInsets.fromLTRB(
                                AppSpacing.pageMargin,
                                0,
                                AppSpacing.pageMargin,
                                AppSpacing.xl,
                              ),
                              itemCount: items.length,
                              separatorBuilder: (_, _) =>
                                  const SizedBox(height: AppSpacing.sm),
                              itemBuilder: (context, index) {
                                final purchase = items[index];
                                return _PurchaseCard(
                                  purchase: purchase,
                                  cancelling: _cancellingId == purchase.id,
                                  onTap: () => context.go(
                                    widget.employeeMode
                                        ? AppRoutes.employeePurchaseDetailPath(
                                            purchase.id,
                                          )
                                        : AppRoutes.purchaseDetailPath(
                                            purchase.id,
                                          ),
                                  ),
                                  onCancel: () => _cancelPurchase(purchase),
                                );
                              },
                            ),
                          );
                        },
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
      bottomNavigationBar: widget.employeeMode
          ? const EmployeeBottomNavigation(
              currentRoute: AppRoutes.employeeInventory,
            )
          : null,
    );
  }
}

class _PurchaseCard extends StatelessWidget {
  const _PurchaseCard({
    required this.purchase,
    required this.cancelling,
    required this.onTap,
    required this.onCancel,
  });

  final Purchase purchase;
  final bool cancelling;
  final VoidCallback onTap;
  final VoidCallback onCancel;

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
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      purchase.purchaseNumber,
                      style: AppTypography.titleMedium.copyWith(
                        color: scheme.onSurface,
                      ),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  StatusChip(
                    label: purchase.statusLabel,
                    tone: purchaseStatusTone(purchase.status),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.xs),
              Text(
                purchase.supplierName.isEmpty
                    ? 'Unknown supplier'
                    : purchase.supplierName,
                style: AppTypography.bodyMedium.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: AppSpacing.sm),
              Row(
                children: [
                  Icon(Symbols.event, size: 16, color: scheme.onSurfaceVariant),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(
                    child: Text(
                      DateFormatter.date(purchase.createdAt),
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                  Text(
                    MoneyFormatter.format(purchase.totalCost),
                    style: AppTypography.monoMedium.copyWith(
                      color: scheme.onSurface,
                    ),
                  ),
                ],
              ),
              if (purchase.isDraft) ...[
                const SizedBox(height: AppSpacing.sm),
                Row(
                  children: [
                    const Spacer(),
                    TextButton.icon(
                      onPressed: cancelling ? null : onCancel,
                      style: TextButton.styleFrom(
                        foregroundColor: scheme.error,
                      ),
                      icon: cancelling
                          ? const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Symbols.cancel, size: 18),
                      label: const Text('Cancel order'),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
