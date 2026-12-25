import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/utils/money_formatter.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/feedback_views.dart';
import '../data/owner_models.dart';
import '../data/owner_repository.dart';
import 'owner_navigation.dart';
import 'owner_widgets.dart';

class CreatePurchaseScreen extends ConsumerStatefulWidget {
  const CreatePurchaseScreen({super.key});

  @override
  ConsumerState<CreatePurchaseScreen> createState() =>
      _CreatePurchaseScreenState();
}

class _CreatePurchaseScreenState extends ConsumerState<CreatePurchaseScreen> {
  AsyncValue<_PurchaseOptions> _options = const AsyncValue.loading();
  final TextEditingController _notesController = TextEditingController();
  final List<_PurchaseItemRow> _rows = [_PurchaseItemRow(0)];
  int _nextRowKey = 1;
  String? _supplierId;
  bool _submitting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  @override
  void dispose() {
    _notesController.dispose();
    for (final row in _rows) {
      row.dispose();
    }
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _options = const AsyncValue.loading());
    try {
      final repository = ref.read(ownerRepositoryProvider);
      final suppliers = (await repository.suppliers())
          .where((supplier) => supplier.isActive)
          .toList(growable: false);
      final products = (await repository.products())
          .where((product) => product.isActive)
          .toList(growable: false);
      if (mounted) {
        setState(
          () => _options = AsyncValue.data(
            _PurchaseOptions(suppliers: suppliers, products: products),
          ),
        );
      }
    } catch (error, stack) {
      if (mounted) setState(() => _options = AsyncValue.error(error, stack));
    }
  }

  ProductOption? _findProduct(String? productId) {
    if (productId == null) return null;
    for (final product in _options.value?.products ?? const <ProductOption>[]) {
      if (product.id == productId) return product;
    }
    return null;
  }

  void _onProductChanged(_PurchaseItemRow row, String? productId) {
    final previous = _findProduct(row.productId);
    final product = _findProduct(productId);
    final currentCost = row.costController.text.trim();
    final keepCost =
        currentCost.isNotEmpty && currentCost != (previous?.costPrice ?? '');
    setState(() {
      row.productId = productId;
      if (row.quantityController.text.trim().isEmpty && product != null) {
        row.quantityController.text = '1';
      }
      if (!keepCost) {
        row.costController.text = product?.costPrice ?? '';
      }
    });
  }

  void _addRow() {
    setState(() => _rows.add(_PurchaseItemRow(_nextRowKey++)));
  }

  void _removeRow(_PurchaseItemRow row) {
    setState(() {
      if (_rows.length == 1) {
        _rows
          ..clear()
          ..add(_PurchaseItemRow(_nextRowKey++));
      } else {
        _rows.remove(row);
      }
    });
    WidgetsBinding.instance.addPostFrameCallback((_) => row.dispose());
  }

  double _lineTotal(_PurchaseItemRow row) {
    if (row.productId == null) return 0;
    final quantity = MoneyFormatter.toDouble(row.quantityController.text);
    final cost = MoneyFormatter.toDouble(row.costController.text);
    if (quantity == null || cost == null) return 0;
    return quantity * cost;
  }

  double get _orderTotal {
    var total = 0.0;
    for (final row in _rows) {
      total += _lineTotal(row);
    }
    return total;
  }

  Future<void> _submit() async {
    final supplierId = _supplierId;
    if (supplierId == null) {
      setState(() => _error = 'Choose a supplier.');
      return;
    }
    final items = <({String productId, String quantity, String unitCost})>[];
    for (final row in _rows) {
      final productId = row.productId;
      if (productId == null) continue;
      final quantity = normalizeDecimalInput(row.quantityController.text);
      final unitCost = normalizeDecimalInput(row.costController.text);
      final quantityValue = MoneyFormatter.toDouble(quantity);
      final costValue = MoneyFormatter.toDouble(unitCost);
      if (quantityValue == null || quantityValue <= 0) {
        setState(
          () => _error =
              'Enter a quantity greater than zero for each selected product.',
        );
        return;
      }
      if (costValue == null || costValue < 0) {
        setState(
          () => _error =
              'Enter a unit cost of zero or more for each selected product.',
        );
        return;
      }
      items.add((productId: productId, quantity: quantity, unitCost: unitCost));
    }
    if (items.isEmpty) {
      setState(() => _error = 'Add at least one product to the order.');
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final purchase = await ref
          .read(ownerRepositoryProvider)
          .createPurchase(
            supplierId: supplierId,
            items: items,
            notes: _notesController.text,
          );
      if (!mounted) return;
      context.go(AppRoutes.purchaseDetailPath(purchase.id));
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _submitting = false;
        _error = error.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: const OwnerPageHeader(
        title: 'New purchase order',
        subtitle: 'Purchasing',
        backRoute: AppRoutes.purchases,
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: _options.when(
            loading: () => const AppLoadingView(),
            error: (error, _) =>
                AppErrorView(message: error.toString(), onRetry: _load),
            data: (options) {
              if (options.suppliers.isEmpty || options.products.isEmpty) {
                return ListView(
                  padding: const EdgeInsets.all(AppSpacing.pageMargin),
                  children: [
                    if (options.suppliers.isEmpty) ...[
                      const OwnerInfoBanner(
                        icon: Symbols.local_shipping,
                        message:
                            'Add a supplier before creating a purchase order.',
                      ),
                      const SizedBox(height: AppSpacing.md),
                      AppButton(
                        label: 'Manage suppliers',
                        icon: Symbols.local_shipping,
                        onPressed: () => context.go(AppRoutes.suppliers),
                      ),
                      const SizedBox(height: AppSpacing.md),
                    ],
                    if (options.products.isEmpty)
                      const OwnerInfoBanner(
                        icon: Symbols.inventory_2,
                        message: 'Add at least one product before creating a purchase order. Products can be added from the web dashboard.',
                      ),
                  ],
                );
              }
              return ListView(
                padding: const EdgeInsets.all(AppSpacing.pageMargin),
                children: [
                  OwnerLabeledField(
                    label: 'Supplier *',
                    child: DropdownButtonFormField<String>(
                      initialValue: _supplierId,
                      isExpanded: true,
                      decoration: const InputDecoration(
                        hintText: 'Select a supplier',
                      ),
                      items: [
                        for (final supplier in options.suppliers)
                          DropdownMenuItem(
                            value: supplier.id,
                            child: Text(
                              supplier.name,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                      ],
                      onChanged: (value) => setState(() => _supplierId = value),
                    ),
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  Text(
                    'Order items',
                    style: AppTypography.titleMedium.copyWith(
                      color: scheme.onSurface,
                    ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  for (var index = 0; index < _rows.length; index++) ...[
                    _buildItemRow(
                      scheme,
                      index,
                      _rows[index],
                      options.products,
                    ),
                    const SizedBox(height: AppSpacing.sm),
                  ],
                  Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: OutlinedButton.icon(
                      onPressed: _addRow,
                      icon: const Icon(Symbols.add, size: 18),
                      label: const Text('Add item'),
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          'Order total',
                          style: AppTypography.titleMedium.copyWith(
                            color: scheme.onSurface,
                          ),
                        ),
                      ),
                      Text(
                        MoneyFormatter.format(_orderTotal),
                        style: AppTypography.monoMedium.copyWith(
                          color: scheme.onSurface,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  OwnerLabeledField(
                    label: 'Notes',
                    child: AppTextField(
                      controller: _notesController,
                      hintText: 'Optional note for the supplier',
                      maxLines: 2,
                      textCapitalization: TextCapitalization.sentences,
                    ),
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: AppSpacing.md),
                    OwnerErrorBanner(message: _error!),
                  ],
                  const SizedBox(height: AppSpacing.lg),
                  AppButton(
                    label: 'Create purchase order',
                    isLoading: _submitting,
                    onPressed: _submitting ? null : _submit,
                  ),
                  const SizedBox(height: AppSpacing.xl),
                ],
              );
            },
          ),
        ),
      ),
    );
  }

  Widget _buildItemRow(
    ColorScheme scheme,
    int index,
    _PurchaseItemRow row,
    List<ProductOption> products,
  ) {
    return Card(
      margin: EdgeInsets.zero,
      key: ValueKey(row.key),
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    'Item ${index + 1}',
                    style: AppTypography.labelLarge.copyWith(
                      color: scheme.onSurface,
                    ),
                  ),
                ),
                IconButton(
                  tooltip: 'Remove item',
                  visualDensity: VisualDensity.compact,
                  onPressed: () => _removeRow(row),
                  icon: Icon(Symbols.delete, color: scheme.onSurfaceVariant),
                ),
              ],
            ),
            DropdownButtonFormField<String>(
              initialValue: row.productId,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Product'),
              items: [
                for (final product in products)
                  DropdownMenuItem(
                    value: product.id,
                    child: Text(
                      '${product.name} (${product.unitSymbol})',
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
              onChanged: (value) => _onProductChanged(row, value),
            ),
            const SizedBox(height: AppSpacing.sm),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: OwnerLabeledField(
                    label: 'Quantity',
                    child: AppTextField(
                      controller: row.quantityController,
                      hintText: 'e.g. 1',
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      onChanged: (_) => setState(() {}),
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: OwnerLabeledField(
                    label: 'Unit cost (TZS)',
                    child: AppTextField(
                      controller: row.costController,
                      hintText: '0',
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      onChanged: (_) => setState(() {}),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.sm),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: Text(
                'Line total: ${MoneyFormatter.format(_lineTotal(row))}',
                style: AppTypography.monoSmall.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _PurchaseOptions {
  const _PurchaseOptions({required this.suppliers, required this.products});

  final List<Supplier> suppliers;
  final List<ProductOption> products;
}

class _PurchaseItemRow {
  _PurchaseItemRow(this.key);

  final int key;
  String? productId;
  final TextEditingController quantityController = TextEditingController();
  final TextEditingController costController = TextEditingController();

  void dispose() {
    quantityController.dispose();
    costController.dispose();
  }
}
