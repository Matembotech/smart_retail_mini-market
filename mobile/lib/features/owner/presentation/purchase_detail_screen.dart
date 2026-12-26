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
import '../../auth/application/permission_providers.dart';
import '../../employee/presentation/employee_navigation.dart';
import '../../employee/presentation/employee_state_screens.dart';
import '../data/owner_models.dart';
import '../data/owner_repository.dart';
import 'owner_navigation.dart';
import 'owner_widgets.dart';

class PurchaseDetailScreen extends ConsumerStatefulWidget {
  const PurchaseDetailScreen({
    super.key,
    required this.purchaseId,
    this.employeeMode = false,
  });

  final String purchaseId;
  final bool employeeMode;

  @override
  ConsumerState<PurchaseDetailScreen> createState() =>
      _PurchaseDetailScreenState();
}

class _PurchaseDetailScreenState extends ConsumerState<PurchaseDetailScreen> {
  AsyncValue<Purchase> _purchase = const AsyncValue.loading();
  final Map<String, TextEditingController> _receiveControllers = {};
  final TextEditingController _noteController = TextEditingController();
  bool _receiving = false;
  String? _receiveError;
  bool _cancelling = false;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  @override
  void dispose() {
    for (final controller in _receiveControllers.values) {
      controller.dispose();
    }
    _noteController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _purchase = const AsyncValue.loading());
    if (widget.purchaseId.isEmpty) {
      setState(
        () => _purchase = AsyncValue.error(
          'Missing purchase order reference.',
          StackTrace.current,
        ),
      );
      return;
    }
    try {
      final purchase = await ref
          .read(ownerRepositoryProvider)
          .purchase(widget.purchaseId);
      if (!mounted) return;
      _resetReceiveControllers(purchase);
      setState(() {
        _purchase = AsyncValue.data(purchase);
        _receiveError = null;
      });
    } catch (error, stack) {
      if (mounted) setState(() => _purchase = AsyncValue.error(error, stack));
    }
  }

  void _resetReceiveControllers(Purchase purchase) {
    for (final controller in _receiveControllers.values) {
      controller.dispose();
    }
    _receiveControllers.clear();
    for (final item in purchase.items) {
      if (item.remainingValue > 0) {
        _receiveControllers[item.id] = TextEditingController(
          text: formatQuantity(item.remainingQuantity),
        );
      }
    }
  }

  Future<void> _receive(Purchase purchase) async {
    final items = <({String purchaseItemId, String quantityReceived})>[];
    for (final item in purchase.items) {
      if (item.remainingValue <= 0) continue;
      final controller = _receiveControllers[item.id];
      final text = normalizeDecimalInput(controller?.text ?? '');
      if (text.isEmpty) continue;
      final value = MoneyFormatter.toDouble(text);
      if (value == null || value <= 0) {
        setState(
          () => _receiveError =
              'Enter a positive received quantity for ${item.productName}, or clear the field to skip it.',
        );
        return;
      }
      if (value > item.remainingValue) {
        setState(
          () => _receiveError =
              'Cannot receive more than the remaining ${formatQuantity(item.remainingQuantity)} ${item.unitSymbol} for ${item.productName}.',
        );
        return;
      }
      items.add((purchaseItemId: item.id, quantityReceived: text));
    }
    if (items.isEmpty) {
      setState(
        () =>
            _receiveError = 'Enter a received quantity for at least one item.',
      );
      return;
    }
    setState(() {
      _receiving = true;
      _receiveError = null;
    });
    try {
      await ref
          .read(ownerRepositoryProvider)
          .receivePurchase(
            purchase.id,
            items: items,
            note: _noteController.text,
          );
      if (!mounted) return;
      _noteController.clear();
      showOwnerSnackBar(
        context,
        'Goods received. Stock and average cost have been updated.',
      );
      await _load();
    } catch (error) {
      if (!mounted) return;
      setState(() => _receiveError = error.toString());
    } finally {
      if (mounted) setState(() => _receiving = false);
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
    setState(() => _cancelling = true);
    try {
      await ref.read(ownerRepositoryProvider).cancelPurchase(purchase.id);
      if (!mounted) return;
      showOwnerSnackBar(context, 'Purchase order cancelled.');
      await _load();
    } catch (error) {
      if (!mounted) return;
      showOwnerSnackBar(context, error.toString());
    } finally {
      if (mounted) setState(() => _cancelling = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final purchase = _purchase.value;
    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: widget.employeeMode
          ? AppBar(
              title: Text(purchase?.purchaseNumber ?? 'Purchase order'),
              leading: IconButton(
                tooltip: 'Back',
                onPressed: () => context.go(AppRoutes.employeePurchases),
                icon: const Icon(Symbols.arrow_back),
              ),
            )
          : OwnerPageHeader(
              title: purchase?.purchaseNumber ?? 'Purchase order',
              subtitle: purchase == null || purchase.supplierName.isEmpty
                  ? 'Purchasing'
                  : purchase.supplierName,
              backRoute: AppRoutes.purchases,
            ),
      body: Column(
        children: [
          if (widget.employeeMode) const EmployeePermissionSyncBanner(),
          Expanded(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 390),
                child: _purchase.when(
                  loading: () => const AppLoadingView(),
                  error: (error, _) =>
                      AppErrorView(message: error.toString(), onRetry: _load),
                  data: _buildContent,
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

  Widget _buildContent(Purchase purchase) {
    final scheme = Theme.of(context).colorScheme;
    final canReceive = ref
        .watch(permissionControllerProvider)
        .canReceivePurchases;
    final receivable = purchase.items
        .where((item) => item.remainingValue > 0)
        .toList(growable: false);
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(AppSpacing.pageMargin),
        children: [
          Card(
            margin: EdgeInsets.zero,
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
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    'Ordered ${DateFormatter.date(purchase.createdAt)}',
                    style: AppTypography.bodyMedium.copyWith(
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
                  if (purchase.notes != null) ...[
                    const SizedBox(height: AppSpacing.xs),
                    Text(
                      purchase.notes!,
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                  const SizedBox(height: AppSpacing.md),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          'Total cost',
                          style: AppTypography.labelMedium.copyWith(
                            color: scheme.onSurfaceVariant,
                          ),
                        ),
                      ),
                      Text(
                        MoneyFormatter.format(purchase.totalCost),
                        style: AppTypography.monoMedium.copyWith(
                          color: scheme.onSurface,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          if (purchase.isCancelled) ...[
            const SizedBox(height: AppSpacing.md),
            const OwnerInfoBanner(
              icon: Symbols.cancel,
              message: 'This purchase order was cancelled.',
            ),
          ],
          if (purchase.isFullyReceived) ...[
            const SizedBox(height: AppSpacing.md),
            const OwnerInfoBanner(
              icon: Symbols.check_circle,
              message: 'Goods received in full. Stock levels and average costs have been updated.',
            ),
          ],
          const SizedBox(height: AppSpacing.lg),
          Text(
            'Items',
            style: AppTypography.titleLarge.copyWith(color: scheme.onSurface),
          ),
          const SizedBox(height: AppSpacing.sm),
          for (final item in purchase.items) ...[
            _ItemCard(item: item),
            const SizedBox(height: AppSpacing.sm),
          ],
          if (purchase.canReceive && canReceive) ...[
            const SizedBox(height: AppSpacing.md),
            Card(
              margin: EdgeInsets.zero,
              child: Padding(
                padding: const EdgeInsets.all(AppSpacing.md),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      'Receive goods',
                      style: AppTypography.titleMedium.copyWith(
                        color: scheme.onSurface,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.xs),
                    Text(
                      'Received quantities are converted to base units and update stock and average cost.',
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.md),
                    for (final item in receivable) ...[
                      OwnerLabeledField(
                        label:
                            '${item.productName} • remaining ${formatQuantity(item.remainingQuantity)} ${item.unitSymbol}',
                        child: AppTextField(
                          controller: _receiveControllers[item.id],
                          hintText: 'Quantity received',
                          keyboardType: const TextInputType.numberWithOptions(
                            decimal: true,
                          ),
                        ),
                      ),
                      const SizedBox(height: AppSpacing.md),
                    ],
                    OwnerLabeledField(
                      label: 'Note',
                      child: AppTextField(
                        controller: _noteController,
                        hintText: 'Optional note for the goods receipt',
                        maxLines: 2,
                        textCapitalization: TextCapitalization.sentences,
                      ),
                    ),
                    if (_receiveError != null) ...[
                      const SizedBox(height: AppSpacing.md),
                      OwnerErrorBanner(message: _receiveError!),
                    ],
                    const SizedBox(height: AppSpacing.md),
                    AppButton(
                      label: 'Receive goods',
                      icon: Symbols.inventory,
                      isLoading: _receiving,
                      onPressed: _receiving ? null : () => _receive(purchase),
                    ),
                  ],
                ),
              ),
            ),
          ],
          if (purchase.isDraft && canReceive) ...[
            const SizedBox(height: AppSpacing.md),
            AppButton(
              label: 'Cancel order',
              icon: Symbols.cancel,
              variant: AppButtonVariant.danger,
              isLoading: _cancelling,
              onPressed: _cancelling ? null : () => _cancelPurchase(purchase),
            ),
          ],
          if (purchase.receipts.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.lg),
            Text(
              'Goods receipts',
              style: AppTypography.titleLarge.copyWith(color: scheme.onSurface),
            ),
            const SizedBox(height: AppSpacing.sm),
            for (var index = 0; index < purchase.receipts.length; index++) ...[
              _ReceiptCard(
                receipt: purchase.receipts[index],
                index: index,
                items: purchase.items,
              ),
              const SizedBox(height: AppSpacing.sm),
            ],
          ],
          const SizedBox(height: AppSpacing.xl),
        ],
      ),
    );
  }
}

class _ItemCard extends StatelessWidget {
  const _ItemCard({required this.item});

  final PurchaseItem item;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      margin: EdgeInsets.zero,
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
                Text(
                  MoneyFormatter.format(item.lineTotal),
                  style: AppTypography.monoSmall.copyWith(
                    color: scheme.onSurface,
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.xs),
            Text(
              '${formatQuantity(item.quantity)} ${item.unitSymbol} @ ${MoneyFormatter.format(item.unitCost)}',
              style: AppTypography.bodyMedium.copyWith(
                color: scheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: AppSpacing.xs),
            Text(
              'Received ${formatQuantity(item.receivedQuantity)} · Remaining ${formatQuantity(item.remainingQuantity)} ${item.unitSymbol}',
              style: AppTypography.bodyMedium.copyWith(
                color: item.remainingValue > 0
                    ? scheme.onSurface
                    : scheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ReceiptCard extends StatelessWidget {
  const _ReceiptCard({
    required this.receipt,
    required this.index,
    required this.items,
  });

  final PurchaseReceipt receipt;
  final int index;
  final List<PurchaseItem> items;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final itemById = {for (final item in items) item.id: item};
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Receipt ${index + 1}',
              style: AppTypography.titleMedium.copyWith(
                color: scheme.onSurface,
              ),
            ),
            const SizedBox(height: AppSpacing.xs),
            Text(
              DateFormatter.dateTime(receipt.createdAt),
              style: AppTypography.bodyMedium.copyWith(
                color: scheme.onSurfaceVariant,
              ),
            ),
            for (final received in receipt.items) ...[
              const SizedBox(height: AppSpacing.xs),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Text(
                      itemById[received.purchaseItemId]?.productName ??
                          'Stock item',
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.onSurface,
                      ),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Text(
                    _receivedLabel(received, itemById[received.purchaseItemId]),
                    style: AppTypography.monoSmall.copyWith(
                      color: scheme.onSurface,
                    ),
                  ),
                ],
              ),
            ],
            if (receipt.note != null) ...[
              const SizedBox(height: AppSpacing.xs),
              Text(
                receipt.note!,
                style: AppTypography.bodyMedium.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  String _receivedLabel(PurchaseReceiptItem received, PurchaseItem? item) {
    final unit = item?.unitSymbol;
    final quantity = formatQuantity(received.quantity);
    final suffix = unit == null || unit.isEmpty ? '' : ' $unit';
    return '+$quantity$suffix';
  }
}
