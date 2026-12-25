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
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/feedback_views.dart';
import '../../../core/widgets/status_chip.dart';
import '../../auth/application/auth_providers.dart';
import '../../auth/application/permission_providers.dart';
import '../../employee/presentation/employee_navigation.dart';
import '../../employee/presentation/employee_state_screens.dart';
import '../data/owner_models.dart';
import '../data/owner_repository.dart';
import 'owner_navigation.dart';
import 'owner_widgets.dart';

class InventoryScreen extends ConsumerStatefulWidget {
  const InventoryScreen({super.key, this.employeeMode = false});

  final bool employeeMode;

  @override
  ConsumerState<InventoryScreen> createState() => _InventoryScreenState();
}

class _InventoryScreenState extends ConsumerState<InventoryScreen> {
  AsyncValue<List<InventoryBalance>> _inventory = const AsyncValue.loading();
  String _query = '';
  bool _lowStockOnly = false;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() => _inventory = const AsyncValue.loading());
    try {
      final items = await ref
          .read(ownerRepositoryProvider)
          .inventory(limit: 200);
      if (mounted) setState(() => _inventory = AsyncValue.data(items));
    } catch (error, stack) {
      if (mounted) setState(() => _inventory = AsyncValue.error(error, stack));
    }
  }

  Future<void> _showAdjust(InventoryBalance item) async {
    final saved = await showOwnerSheet<bool>(
      context,
      title: 'Adjust stock',
      builder: (sheetContext) => _AdjustStockSheet(item: item),
    );
    if (saved == true && mounted) {
      showOwnerSnackBar(
        context,
        'Stock updated and recorded in the audit trail.',
      );
      await _load();
    }
  }

  Future<void> _showReorder(InventoryBalance item) async {
    final saved = await showOwnerSheet<bool>(
      context,
      title: 'Reorder level',
      builder: (sheetContext) => _ReorderLevelSheet(item: item),
    );
    if (saved == true && mounted) {
      showOwnerSnackBar(context, 'Reorder level updated.');
      await _load();
    }
  }

  void _showMovements(InventoryBalance item) {
    showOwnerSheet<void>(
      context,
      title: 'Stock history',
      builder: (sheetContext) => _MovementHistorySheet(item: item),
    );
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final permissions = ref.watch(permissionControllerProvider);
    final canAdjust = permissions.canAdjustStock;
    final canReceivePurchases = permissions.canReceivePurchases;
    final source = _inventory.value ?? const <InventoryBalance>[];
    final lowStockCount = source.where((item) => item.isLowStock).length;
    final query = _query.trim().toLowerCase();
    final items = source
        .where((item) {
          if (_lowStockOnly && !item.isLowStock) return false;
          return query.isEmpty ||
              item.productName.toLowerCase().contains(query);
        })
        .toList(growable: false);

    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: widget.employeeMode
          ? AppBar(
              title: const Text('Inventory'),
              actions: [
                if (canReceivePurchases)
                  IconButton(
                    tooltip: 'Receive purchases',
                    onPressed: () => context.go(AppRoutes.employeePurchases),
                    icon: const Icon(Symbols.local_shipping),
                  ),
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
              title: 'Inventory',
              subtitle: _inventory.hasValue
                  ? '${source.length} products tracked'
                  : 'Stock balances',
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
                    Padding(
                      padding: const EdgeInsets.fromLTRB(
                        AppSpacing.pageMargin,
                        AppSpacing.lg,
                        AppSpacing.pageMargin,
                        AppSpacing.sm,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          TextField(
                            onChanged: (value) =>
                                setState(() => _query = value),
                            decoration: const InputDecoration(
                              hintText: 'Search product...',
                              prefixIcon: Icon(Symbols.search),
                            ),
                          ),
                          if (_inventory.hasValue) ...[
                            const SizedBox(height: AppSpacing.sm),
                            OutlinedButton.icon(
                              onPressed: () => setState(
                                () => _lowStockOnly = !_lowStockOnly,
                              ),
                              style: _lowStockOnly
                                  ? OutlinedButton.styleFrom(
                                      backgroundColor:
                                          scheme.tertiaryContainer,
                                      foregroundColor:
                                          scheme.onTertiaryContainer,
                                    )
                                  : null,
                              icon: const Icon(Symbols.warning, size: 18),
                              label: Text('Low stock only ($lowStockCount)'),
                            ),
                          ],
                        ],
                      ),
                    ),
                    Expanded(
                      child: _inventory.when(
                        loading: () => const AppLoadingView(),
                        error: (error, _) => AppErrorView(
                          message: error.toString(),
                          onRetry: _load,
                        ),
                        data: (_) {
                          if (source.isEmpty) {
                            return const AppEmptyView(
                              icon: Symbols.warehouse,
                              title: 'No stock yet',
                              message:
                                  'Stock appears here after products are received or adjusted.',
                            );
                          }
                          if (items.isEmpty) {
                            return const AppEmptyView(
                              icon: Symbols.search_off,
                              title: 'No matching products',
                              message:
                                  'Try another search or clear the low-stock filter.',
                            );
                          }
                          return RefreshIndicator(
                            onRefresh: () async {
                              if (widget.employeeMode) {
                                await ref
                                    .read(permissionControllerProvider.notifier)
                                    .refresh(force: true);
                              }
                              await _load();
                            },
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
                                final item = items[index];
                                return _InventoryCard(
                                  item: item,
                                  canAdjust: canAdjust,
                                  onHistory: () => _showMovements(item),
                                  onAdjust: () => _showAdjust(item),
                                  onReorder: () => _showReorder(item),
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

class _InventoryCard extends StatelessWidget {
  const _InventoryCard({
    required this.item,
    required this.canAdjust,
    required this.onHistory,
    required this.onAdjust,
    required this.onReorder,
  });

  final InventoryBalance item;
  final bool canAdjust;
  final VoidCallback onHistory;
  final VoidCallback onAdjust;
  final VoidCallback onReorder;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final quantityColor = item.isLowStock ? scheme.error : scheme.onSurface;
    return Card(
      margin: EdgeInsets.zero,
      child: InkWell(
        borderRadius: BorderRadius.circular(AppRadius.lg),
        onTap: onHistory,
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.md),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Text(
                      item.productName,
                      style: AppTypography.titleMedium.copyWith(
                        color: scheme.onSurface,
                      ),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  StatusChip(
                    label: item.isLowStock ? 'Low stock' : 'In stock',
                    tone: item.isLowStock
                        ? AppStatusTone.warning
                        : AppStatusTone.success,
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.sm),
              Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    formatQuantity(item.onHandBaseQty),
                    style: AppTypography.headlineLarge.copyWith(
                      color: quantityColor,
                    ),
                  ),
                  if (item.baseUnitSymbol.isNotEmpty) ...[
                    const SizedBox(width: AppSpacing.xs),
                    Padding(
                      padding: const EdgeInsets.only(bottom: 3),
                      child: Text(
                        item.baseUnitSymbol,
                        style: AppTypography.bodyMedium.copyWith(
                          color: scheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                  ],
                  const Spacer(),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Text(
                        'Reorder level',
                        style: AppTypography.labelSmall.copyWith(
                          color: scheme.onSurfaceVariant,
                        ),
                      ),
                      Text(
                        formatQuantity(item.reorderLevel),
                        style: AppTypography.monoSmall.copyWith(
                          color: scheme.onSurface,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
              if (canAdjust) ...[
                const SizedBox(height: AppSpacing.md),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: onAdjust,
                        icon: const Icon(Symbols.tune, size: 18),
                        label: const Text('Adjust'),
                      ),
                    ),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: onReorder,
                        icon: const Icon(Symbols.edit, size: 18),
                        label: const Text('Reorder'),
                      ),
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

class _AdjustStockSheet extends ConsumerStatefulWidget {
  const _AdjustStockSheet({required this.item});

  final InventoryBalance item;

  @override
  ConsumerState<_AdjustStockSheet> createState() => _AdjustStockSheetState();
}

class _AdjustStockSheetState extends ConsumerState<_AdjustStockSheet> {
  final TextEditingController _deltaController = TextEditingController();
  final TextEditingController _reorderController = TextEditingController();
  final TextEditingController _reasonController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _deltaController.dispose();
    _reorderController.dispose();
    _reasonController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final item = widget.item;
    final delta = normalizeDecimalInput(_deltaController.text);
    final reorder = normalizeDecimalInput(_reorderController.text);
    final reason = _reasonController.text.trim();
    final password = _passwordController.text;
    if (delta.isEmpty && reorder.isEmpty) {
      setState(
        () => _error = 'Enter a quantity change or a new reorder level.',
      );
      return;
    }
    if (delta.isNotEmpty) {
      final value = MoneyFormatter.toDouble(delta);
      if (value == null || value == 0) {
        setState(() => _error = 'Enter a non-zero quantity change.');
        return;
      }
    }
    if (reorder.isNotEmpty) {
      final value = MoneyFormatter.toDouble(reorder);
      if (value == null || value < 0) {
        setState(() => _error = 'Enter a reorder level of zero or more.');
        return;
      }
    }
    if (reason.length < 3) {
      setState(() => _error = 'A reason is required (at least 3 characters).');
      return;
    }
    if (password.isEmpty) {
      setState(() => _error = 'Enter your password to authorise.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final token = await ref
          .read(authControllerProvider.notifier)
          .reauthenticate(password);
      if (token.isEmpty) {
        throw StateError('Re-authentication did not return a token.');
      }
      await ref
          .read(ownerRepositoryProvider)
          .adjustStock(
            productId: item.productId,
            quantityDelta: delta.isEmpty ? null : delta,
            reorderLevel: reorder.isEmpty ? null : reorder,
            reason: reason,
            reauthToken: token,
          );
      if (!mounted) return;
      Navigator.of(context).pop(true);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _saving = false;
        _error = error.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final item = widget.item;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        OwnerInfoBanner(
          icon: Symbols.warehouse,
          message:
              '${item.productName}: ${formatQuantity(item.onHandBaseQty)} ${item.baseUnitSymbol} on hand, reorder at ${formatQuantity(item.reorderLevel)}.',
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Quantity change (optional)',
          child: AppTextField(
            controller: _deltaController,
            hintText: 'e.g. -2 or 10',
            keyboardType: const TextInputType.numberWithOptions(
              decimal: true,
              signed: true,
            ),
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'New reorder level (optional)',
          child: AppTextField(
            controller: _reorderController,
            hintText: 'Current: ${formatQuantity(item.reorderLevel)}',
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Reason *',
          child: AppTextField(
            controller: _reasonController,
            hintText: 'Why is the stock changing? Recorded in the audit trail.',
            maxLines: 2,
            textCapitalization: TextCapitalization.sentences,
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Your password *',
          child: AppTextField(
            controller: _passwordController,
            hintText: 'Re-authenticate to authorise',
            obscureText: true,
          ),
        ),
        if (_error != null) ...[
          const SizedBox(height: AppSpacing.md),
          OwnerErrorBanner(message: _error!),
        ],
        const SizedBox(height: AppSpacing.lg),
        AppButton(
          label: 'Adjust stock',
          isLoading: _saving,
          onPressed: _saving ? null : _submit,
        ),
      ],
    );
  }
}

class _ReorderLevelSheet extends ConsumerStatefulWidget {
  const _ReorderLevelSheet({required this.item});

  final InventoryBalance item;

  @override
  ConsumerState<_ReorderLevelSheet> createState() => _ReorderLevelSheetState();
}

class _ReorderLevelSheetState extends ConsumerState<_ReorderLevelSheet> {
  late final TextEditingController _levelController;
  final TextEditingController _reasonController = TextEditingController();
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _levelController = TextEditingController(
      text: formatQuantity(widget.item.reorderLevel),
    );
  }

  @override
  void dispose() {
    _levelController.dispose();
    _reasonController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final level = normalizeDecimalInput(_levelController.text);
    final value = MoneyFormatter.toDouble(level);
    if (level.isEmpty || value == null || value < 0) {
      setState(() => _error = 'Enter a reorder level of zero or more.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final reason = _reasonController.text.trim();
      await ref
          .read(ownerRepositoryProvider)
          .setReorderLevel(
            widget.item.productId,
            level,
            reason: reason.isEmpty ? 'Updated from mobile owner app' : reason,
          );
      if (!mounted) return;
      Navigator.of(context).pop(true);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _saving = false;
        _error = error.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        OwnerInfoBanner(
          icon: Symbols.warehouse,
          message:
              '${widget.item.productName}: currently ${formatQuantity(widget.item.onHandBaseQty)} ${widget.item.baseUnitSymbol} on hand.',
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Reorder level *',
          child: AppTextField(
            controller: _levelController,
            hintText: 'Alert when stock reaches this level',
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Reason',
          child: AppTextField(
            controller: _reasonController,
            hintText: 'Optional note for the audit trail',
            textCapitalization: TextCapitalization.sentences,
          ),
        ),
        if (_error != null) ...[
          const SizedBox(height: AppSpacing.md),
          OwnerErrorBanner(message: _error!),
        ],
        const SizedBox(height: AppSpacing.lg),
        AppButton(
          label: 'Save reorder level',
          isLoading: _saving,
          onPressed: _saving ? null : _submit,
        ),
      ],
    );
  }
}

class _MovementHistorySheet extends ConsumerStatefulWidget {
  const _MovementHistorySheet({required this.item});

  final InventoryBalance item;

  @override
  ConsumerState<_MovementHistorySheet> createState() =>
      _MovementHistorySheetState();
}

class _MovementHistorySheetState extends ConsumerState<_MovementHistorySheet> {
  AsyncValue<List<StockMovement>> _movements = const AsyncValue.loading();

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() => _movements = const AsyncValue.loading());
    try {
      final movements = await ref
          .read(ownerRepositoryProvider)
          .inventoryMovements(productId: widget.item.productId, limit: 25);
      if (mounted) setState(() => _movements = AsyncValue.data(movements));
    } catch (error, stack) {
      if (mounted) setState(() => _movements = AsyncValue.error(error, stack));
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        OwnerInfoBanner(
          icon: Symbols.history,
          message:
              '${widget.item.productName}: ${formatQuantity(widget.item.onHandBaseQty)} ${widget.item.baseUnitSymbol} on hand.',
        ),
        const SizedBox(height: AppSpacing.md),
        _movements.when(
          loading: () => const Padding(
            padding: EdgeInsets.all(AppSpacing.lg),
            child: Center(child: CircularProgressIndicator()),
          ),
          error: (error, _) => Column(
            children: [
              OwnerErrorBanner(message: error.toString()),
              const SizedBox(height: AppSpacing.sm),
              AppButton(
                label: 'Retry',
                variant: AppButtonVariant.secondary,
                expand: false,
                onPressed: _load,
              ),
            ],
          ),
          data: (movements) {
            if (movements.isEmpty) {
              return Text(
                'No stock movements recorded yet.',
                style: AppTypography.bodyMedium.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              );
            }
            return Column(
              children: [
                for (var index = 0; index < movements.length; index++) ...[
                  if (index > 0) const Divider(height: 1),
                  _MovementRow(movement: movements[index]),
                ],
              ],
            );
          },
        ),
      ],
    );
  }
}

class _MovementRow extends StatelessWidget {
  const _MovementRow({required this.movement});

  final StockMovement movement;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final delta = MoneyFormatter.toDouble(movement.baseQuantityDelta) ?? 0;
    final deltaText =
        '${delta > 0 ? '+' : ''}${formatQuantity(movement.baseQuantityDelta)}';
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AppSpacing.sm),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  movement.typeLabel,
                  style: AppTypography.titleMedium.copyWith(
                    color: scheme.onSurface,
                  ),
                ),
                if (movement.reason != null) ...[
                  const SizedBox(height: 2),
                  Text(
                    movement.reason!,
                    style: AppTypography.bodyMedium.copyWith(
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
                ],
                const SizedBox(height: 2),
                Text(
                  DateFormatter.dateTime(movement.createdAt),
                  style: AppTypography.labelSmall.copyWith(
                    color: scheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: AppSpacing.sm),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                deltaText,
                style: AppTypography.monoSmall.copyWith(
                  color: delta < 0 ? scheme.error : scheme.primary,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                'Balance ${formatQuantity(movement.balanceAfter)}',
                style: AppTypography.labelSmall.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
