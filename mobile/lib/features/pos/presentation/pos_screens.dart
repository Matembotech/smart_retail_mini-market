import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/storage/offline_queue_repository.dart';
import '../../../core/sync/sync_service.dart';
import '../../../core/utils/money_formatter.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/product_image_thumbnail.dart';
import '../../auth/application/auth_providers.dart';
import '../../auth/application/permission_providers.dart';
import '../../employee/presentation/employee_navigation.dart';
import '../../employee/presentation/employee_state_screens.dart';
import '../../notifications/presentation/notifications_screen.dart';
import '../application/pos_controller.dart';
import '../data/pos_models.dart';
import 'barcode_scanner_screen.dart';

class PosCheckoutScreen extends ConsumerStatefulWidget {
  const PosCheckoutScreen({super.key});

  @override
  ConsumerState<PosCheckoutScreen> createState() => _PosCheckoutScreenState();
}

class _PosCheckoutScreenState extends ConsumerState<PosCheckoutScreen> {
  bool _showUnknownBarcode = false;
  String? _scanNotice;
  bool _didAddPartialItems = false;

  Future<void> _scanBarcode() async {
    final barcodes = await openBarcodeScanner(context);
    if (barcodes == null || barcodes.isEmpty || !mounted) return;
    final result = await ref
        .read(posControllerProvider.notifier)
        .addBarcodes(barcodes);
    if (!mounted) return;
    if (result.addedCount > 0 && !result.hasFailures) {
      setState(() {
        _showUnknownBarcode = false;
        _scanNotice = null;
        _didAddPartialItems = false;
      });
      context.go(AppRoutes.currentSale);
      return;
    }
    final failed = result.failedBarcodes;
    final message = result.addedCount > 0
        ? 'Added ${result.addedCount} '
              '${result.addedCount == 1 ? 'item' : 'items'}. '
              'Not found: ${failed.join(', ')}'
        : failed.isNotEmpty
        ? 'Barcode not found: ${failed.join(', ')}'
        : (result.error ?? 'Could not add scanned items.');
    setState(() {
      _showUnknownBarcode = true;
      _scanNotice = message;
      _didAddPartialItems = result.addedCount > 0;
    });
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final pos = ref.watch(posControllerProvider);
    final sale = pos.sale;
    final auth = ref.watch(authControllerProvider).value;
    final itemCount = sale?.itemCount ?? 0;
    final total = sale?.grandTotal ?? 0;

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text('POS'),
            Text(
              auth == null ? 'Employee' : auth.user.displayName,
              style: const TextStyle(fontSize: 12),
            ),
          ],
        ),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: AppSpacing.pageMargin),
            child: Row(
              children: [
                if (auth != null && !auth.user.isOwner)
                  IconButton(
                    tooltip: 'Refresh permissions',
                    onPressed: () => ref
                        .read(permissionControllerProvider.notifier)
                        .refresh(force: true),
                    icon: const Icon(Symbols.refresh),
                  ),
                const NotificationBellButton(),
                IconButton(
                  tooltip: 'Sales history',
                  onPressed: () => context.go(AppRoutes.salesHistory),
                  icon: const Icon(Symbols.history),
                ),
                IconButton(
                  tooltip: 'Sync status',
                  onPressed: () => context.go(AppRoutes.syncStatus),
                  style: IconButton.styleFrom(
                    backgroundColor: scheme.surfaceContainerLowest,
                    foregroundColor: scheme.primary,
                  ),
                  icon: const Icon(Symbols.cloud_sync),
                ),
                const SizedBox(width: 8),
                PopupMenuButton<String>(
                  tooltip: 'Account',
                  onSelected: (value) async {
                    if (value == 'logout') {
                      await ref.read(authControllerProvider.notifier).logout();
                      if (context.mounted) context.go(AppRoutes.login);
                    }
                  },
                  itemBuilder: (_) => const [
                    PopupMenuItem(value: 'logout', child: Text('Sign out')),
                  ],
                  child: CircleAvatar(
                    radius: 18,
                    child: Text(auth?.user.initials ?? 'POS'),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
      body: Column(
        children: [
          if (auth != null && !auth.user.isOwner)
            const EmployeePermissionSyncBanner(),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.pageMargin),
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 390),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      SizedBox(
                        width: 176,
                        height: 176,
                        child: OutlinedButton(
                          onPressed: pos.isLoading ? null : _scanBarcode,
                          style: OutlinedButton.styleFrom(
                            side: BorderSide(width: 2, color: scheme.secondary),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(AppRadius.lg),
                            ),
                          ),
                          child: pos.isLoading
                              ? const CircularProgressIndicator()
                              : Column(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    Icon(
                                      Symbols.qr_code_scanner,
                                      size: 48,
                                      color: scheme.primary,
                                    ),
                                    const SizedBox(height: AppSpacing.sm),
                                    const Text(
                                      'Scan Product',
                                      style: AppTypography.titleMedium,
                                    ),
                                    Text(
                                      '(Barcode)',
                                      style: AppTypography.labelSmall.copyWith(
                                        color: scheme.onSurfaceVariant,
                                      ),
                                    ),
                                  ],
                                ),
                        ),
                      ),
                      if (_showUnknownBarcode) ...[
                        const SizedBox(height: AppSpacing.lg),
                        Container(
                          width: double.infinity,
                          padding: const EdgeInsets.all(AppSpacing.md),
                          decoration: BoxDecoration(
                            color: scheme.tertiaryContainer,
                            borderRadius: BorderRadius.circular(AppRadius.md),
                          ),
                          child: Row(
                            children: [
                              Expanded(
                                child: Text(
                                  _scanNotice ?? pos.error ?? 'Barcode not found. Search product manually.',
                                  style: AppTypography.bodyMedium.copyWith(
                                    color: scheme.onTertiaryContainer,
                                  ),
                                ),
                              ),
                              if (_didAddPartialItems)
                                TextButton(
                                  onPressed: () =>
                                      context.go(AppRoutes.currentSale),
                                  child: const Text('View Cart'),
                                )
                              else
                                TextButton(
                                  onPressed: () =>
                                      context.go(AppRoutes.productSearch),
                                  child: const Text('Search'),
                                ),
                            ],
                          ),
                        ),
                      ],
                      const SizedBox(height: AppSpacing.lg),
                      Text(
                        'or',
                        style: AppTypography.labelMedium.copyWith(
                          color: scheme.onSurfaceVariant,
                        ),
                      ),
                      const SizedBox(height: AppSpacing.lg),
                      SizedBox(
                        width: double.infinity,
                        height: 48,
                        child: OutlinedButton.icon(
                          onPressed: () => context.go(AppRoutes.productSearch),
                          icon: const Icon(Symbols.search),
                          label: const Text('Search Product'),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
      bottomNavigationBar: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            padding: const EdgeInsets.all(AppSpacing.pageMargin),
            decoration: BoxDecoration(
              color: scheme.surfaceContainerLowest,
              border: Border(top: BorderSide(color: scheme.outlineVariant)),
            ),
            child: Row(
              children: [
                Icon(Symbols.shopping_cart, color: scheme.primary),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Text(
                    'Items: $itemCount · ${MoneyFormatter.format(total)}',
                    style: AppTypography.titleMedium,
                  ),
                ),
                FilledButton(
                  onPressed: () => context.go(AppRoutes.currentSale),
                  child: const Text('View Cart'),
                ),
              ],
            ),
          ),
          if (auth != null && !auth.user.isOwner)
            const EmployeeBottomNavigation(currentRoute: AppRoutes.posCheckout),
        ],
      ),
    );
  }
}

class ProductSearchScreen extends ConsumerStatefulWidget {
  const ProductSearchScreen({super.key});

  @override
  ConsumerState<ProductSearchScreen> createState() =>
      _ProductSearchScreenState();
}

class _ProductSearchScreenState extends ConsumerState<ProductSearchScreen> {
  String _categoryId = 'All';
  String _query = '';

  @override
  void initState() {
    super.initState();
    Future.microtask(
      () => ref.read(posControllerProvider.notifier).loadCatalogue(),
    );
  }

  Future<void> _addProduct(PosProduct product) async {
    final success = await ref
        .read(posControllerProvider.notifier)
        .addProduct(product);
    if (!mounted) return;
    if (success) {
      context.go(AppRoutes.currentSale);
    } else {
      final error = ref.read(posControllerProvider).error;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(error ?? 'Could not add product')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final pos = ref.watch(posControllerProvider);
    var products = pos.products.where((product) {
      final matchesCategory =
          _categoryId == 'All' || product.categoryId == _categoryId;
      final matchesQuery = product.name.toLowerCase().contains(
        _query.toLowerCase(),
      );
      return matchesCategory && matchesQuery;
    }).toList();

    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          tooltip: 'Back',
          onPressed: () => context.go(AppRoutes.posCheckout),
          icon: const Icon(Symbols.arrow_back),
        ),
        title: const Text('Product Search'),
      ),
      body: Padding(
        padding: const EdgeInsets.all(AppSpacing.pageMargin),
        child: Column(
          children: [
            TextField(
              onChanged: (value) => setState(() => _query = value),
              decoration: const InputDecoration(
                hintText: 'Search products...',
                prefixIcon: Icon(Symbols.search),
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            SizedBox(
              height: 40,
              child: ListView(
                scrollDirection: Axis.horizontal,
                children: [
                  _categoryChip(scheme, 'All', 'All'),
                  ...pos.categories.map(
                    (category) =>
                        _categoryChip(scheme, category.id, category.name),
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            if (pos.error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                child: Text(pos.error!, style: TextStyle(color: scheme.error)),
              ),
            Expanded(
              child: pos.isLoading
                  ? const Center(child: CircularProgressIndicator())
                  : products.isEmpty
                  ? const Center(child: Text('No products found'))
                  : ListView.separated(
                      itemCount: products.length,
                      separatorBuilder: (_, _) =>
                          Divider(color: scheme.outlineVariant),
                      itemBuilder: (context, index) {
                        final product = products[index];
                        return ListTile(
                          contentPadding: EdgeInsets.zero,
                          leading: ProductImageThumbnail(
                            imageUrl: product.imageUrl,
                            size: 48,
                          ),
                          title: Text(product.name),
                          subtitle: Text(
                            MoneyFormatter.format(product.baseSellingPrice),
                          ),
                          trailing: IconButton.filled(
                            tooltip: 'Add ${product.name}',
                            onPressed: pos.isLoading
                                ? null
                                : () => _addProduct(product),
                            icon: const Icon(Symbols.add),
                          ),
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _categoryChip(ColorScheme scheme, String id, String label) {
    final selected = id == _categoryId;
    return Padding(
      padding: const EdgeInsets.only(right: AppSpacing.xs),
      child: ChoiceChip(
        label: Text(label),
        selected: selected,
        onSelected: (_) => setState(() => _categoryId = id),
        selectedColor: scheme.primary,
        labelStyle: TextStyle(
          color: selected ? scheme.onPrimary : scheme.onSurfaceVariant,
        ),
      ),
    );
  }
}

class CurrentSaleScreen extends ConsumerWidget {
  const CurrentSaleScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    final pos = ref.watch(posControllerProvider);
    final canApplyDiscount = ref
        .watch(permissionControllerProvider)
        .canApplyDiscount;
    final sale = pos.sale;
    final itemCount = sale?.itemCount ?? 0;

    Future<void> clearSale() async {
      final success = await ref
          .read(posControllerProvider.notifier)
          .clearSale();
      if (context.mounted && !success) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(pos.error ?? 'Could not clear sale')),
        );
      }
    }

    Future<void> scanBarcode() async {
      final barcodes = await openBarcodeScanner(context);
      if (barcodes == null || barcodes.isEmpty || !context.mounted) return;
      final result = await ref
          .read(posControllerProvider.notifier)
          .addBarcodes(barcodes);
      if (!context.mounted || (result.addedCount > 0 && !result.hasFailures)) {
        return;
      }
      final failed = result.failedBarcodes;
      final message = result.addedCount > 0
          ? 'Added ${result.addedCount} '
                '${result.addedCount == 1 ? 'item' : 'items'}. '
                'Not found: ${failed.join(', ')}'
          : failed.isNotEmpty
          ? 'Barcode not found: ${failed.join(', ')}'
          : (result.error ?? 'Barcode not found. Search product manually.');
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(message)));
    }

    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          onPressed: () => context.go(AppRoutes.posCheckout),
          icon: const Icon(Symbols.arrow_back),
        ),
        title: const Text('Current Sale'),
        actions: [
          IconButton(
            tooltip: 'Scan barcode',
            onPressed: pos.isLoading ? null : scanBarcode,
            icon: const Icon(Symbols.qr_code_scanner),
          ),
          if (canApplyDiscount)
            IconButton(
              tooltip: 'Apply discount',
              onPressed: pos.isLoading
                  ? null
                  : () async {
                      final amountController = TextEditingController();
                      final reasonController = TextEditingController();
                      final passwordController = TextEditingController();
                      final values = await showDialog<Map<String, dynamic>>(
                        context: context,
                        builder: (dialogContext) => AlertDialog(
                          title: const Text('Apply discount'),
                          content: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              TextField(
                                controller: amountController,
                                keyboardType: TextInputType.number,
                                decoration: const InputDecoration(
                                  labelText: 'Discount amount (TZS)',
                                ),
                              ),
                              const SizedBox(height: AppSpacing.sm),
                              TextField(
                                controller: reasonController,
                                decoration: const InputDecoration(
                                  labelText: 'Reason',
                                ),
                              ),
                              const SizedBox(height: AppSpacing.sm),
                              AppTextField(
                                controller: passwordController,
                                label: 'Your password (required)',
                                obscureText: true,
                              ),
                            ],
                          ),
                          actions: [
                            TextButton(
                              onPressed: () => Navigator.pop(dialogContext),
                              child: const Text('Cancel'),
                            ),
                            FilledButton(
                              onPressed: () => Navigator.pop(dialogContext, {
                                'amount': amountController.text,
                                'reason': reasonController.text,
                                'password': passwordController.text,
                              }),
                              child: const Text('Apply'),
                            ),
                          ],
                        ),
                      );
                      if (values == null) return;
                      final amount =
                          double.tryParse(
                            values['amount']!.replaceAll(',', '').trim(),
                          ) ??
                          0;
                      if (amount <= 0) return;
                      final password = (values['password'] as String? ?? '')
                          .trim();
                      if (password.isEmpty) {
                        if (context.mounted) {
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(
                              content: Text(
                                'Enter your password to authorize the price change.',
                              ),
                            ),
                          );
                        }
                        return;
                      }
                      final reauthToken = await ref
                          .read(authControllerProvider.notifier)
                          .reauthenticate(password);
                      final success = await ref
                          .read(posControllerProvider.notifier)
                          .applyDiscount(
                            amount,
                            reason: values['reason']?.trim(),
                            reauthToken: reauthToken,
                          );
                      if (context.mounted && !success) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(
                            content: Text(
                              ref.read(posControllerProvider).error ??
                                  'Could not apply discount',
                            ),
                          ),
                        );
                      }
                    },
              icon: const Icon(Symbols.percent),
            ),
          IconButton(
            tooltip: 'Clear sale',
            onPressed: pos.isLoading ? null : clearSale,
            icon: const Icon(Symbols.delete),
          ),
        ],
      ),
      body: sale == null
          ? const Center(child: CircularProgressIndicator())
          : Padding(
              padding: const EdgeInsets.all(AppSpacing.pageMargin),
              child: Column(
                children: [
                  Card(
                    child: sale.items.isEmpty
                        ? const Padding(
                            padding: EdgeInsets.all(AppSpacing.xl),
                            child: Text('No items in the sale'),
                          )
                        : Column(
                            children: [
                              for (
                                var index = 0;
                                index < sale.items.length;
                                index++
                              ) ...[
                                if (index > 0)
                                  Divider(
                                    height: 1,
                                    color: scheme.outlineVariant,
                                  ),
                                _CartRow(
                                  item: sale.items[index],
                                  enabled: !pos.isLoading,
                                  onChanged: (quantity) async {
                                    if (quantity <= 0) {
                                      await ref
                                          .read(posControllerProvider.notifier)
                                          .removeItem(sale.items[index]);
                                    } else {
                                      await ref
                                          .read(posControllerProvider.notifier)
                                          .updateItem(
                                            sale.items[index],
                                            quantity,
                                          );
                                    }
                                  },
                                ),
                              ],
                            ],
                          ),
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(AppSpacing.lg),
                      child: Column(
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text('Items:'),
                              Text(
                                '$itemCount',
                                style: AppTypography.monoMedium,
                              ),
                            ],
                          ),
                          const SizedBox(height: AppSpacing.sm),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text('Subtotal'),
                              Text(
                                MoneyFormatter.format(sale.subtotal),
                                style: AppTypography.monoMedium,
                              ),
                            ],
                          ),
                          if (sale.discountTotal > 0) ...[
                            const SizedBox(height: AppSpacing.sm),
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                const Text('Discount'),
                                Text(
                                  '- ${MoneyFormatter.format(sale.discountTotal)}',
                                  style: AppTypography.monoMedium.copyWith(
                                    color: scheme.error,
                                  ),
                                ),
                              ],
                            ),
                          ],
                          const SizedBox(height: AppSpacing.sm),
                          Divider(color: scheme.outlineVariant),
                          const SizedBox(height: AppSpacing.sm),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text('Total Amount'),
                              Text(
                                MoneyFormatter.format(sale.grandTotal),
                                style: AppTypography.headlineMedium.copyWith(
                                  color: scheme.primary,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.pageMargin),
          child: Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: pos.isLoading ? null : clearSale,
                  child: const Text('Clear Sale'),
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: FilledButton(
                  onPressed: pos.isLoading || sale == null || sale.items.isEmpty
                      ? null
                      : () => context.go(AppRoutes.paymentConfirmation),
                  child: const Text('Proceed to Payment'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CartRow extends StatelessWidget {
  const _CartRow({
    required this.item,
    required this.onChanged,
    this.enabled = true,
  });

  final PosSaleItem item;
  final ValueChanged<double> onChanged;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(AppSpacing.md),
      child: Row(
        children: [
          ProductImageThumbnail(imageUrl: item.productImageUrl, size: 48),
          const SizedBox(width: AppSpacing.md),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(item.productName, style: AppTypography.titleMedium),
                Text(
                  '${MoneyFormatter.format(item.unitPrice)} / ${item.unitSymbol}',
                  style: AppTypography.monoSmall,
                ),
              ],
            ),
          ),
          IconButton.outlined(
            onPressed: enabled ? () => onChanged(item.quantity - 1) : null,
            icon: const Text('−'),
          ),
          SizedBox(
            width: 40,
            child: Text(
              item.quantity.toStringAsFixed(
                item.quantity.truncateToDouble() == item.quantity ? 0 : 2,
              ),
              textAlign: TextAlign.center,
              style: AppTypography.monoMedium,
            ),
          ),
          IconButton.outlined(
            onPressed: enabled ? () => onChanged(item.quantity + 1) : null,
            icon: const Icon(Symbols.add),
          ),
        ],
      ),
    );
  }
}

class PaymentConfirmationScreen extends ConsumerStatefulWidget {
  const PaymentConfirmationScreen({super.key});

  @override
  ConsumerState<PaymentConfirmationScreen> createState() =>
      _PaymentConfirmationScreenState();
}

class _PaymentConfirmationScreenState
    extends ConsumerState<PaymentConfirmationScreen> {
  String _method = 'Cash';
  late final TextEditingController _cashController = TextEditingController(
    text: '0',
  );

  @override
  void dispose() {
    _cashController.dispose();
    super.dispose();
  }

  String get _wireMethod => switch (_method) {
    'M-Pesa' => 'mpesa',
    'Bank Card' => 'bank_card',
    _ => 'cash',
  };

  Future<void> _confirm() async {
    final pos = ref.read(posControllerProvider);
    final sale = pos.sale;
    if (sale == null) return;
    final tendered =
        double.tryParse(_cashController.text.replaceAll(',', '').trim()) ?? 0;
    final success = await ref
        .read(posControllerProvider.notifier)
        .confirmPayment(
          method: _wireMethod,
          amount: sale.amountDue,
          amountTendered: _wireMethod == 'cash' ? tendered : null,
        );
    if (!mounted) return;
    final updated = ref.read(posControllerProvider);
    if (updated.error != null) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(updated.error!)));
    }
    if (success && updated.receipt != null) {
      context.go(AppRoutes.receipt);
    } else if (success) {
      context.go(AppRoutes.syncStatus);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final pos = ref.watch(posControllerProvider);
    final sale = pos.sale;
    final total = sale?.amountDue ?? 0;
    final tendered =
        double.tryParse(_cashController.text.replaceAll(',', '').trim()) ?? 0;
    final change = tendered - total;

    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          onPressed: () => context.go(AppRoutes.currentSale),
          icon: const Icon(Symbols.arrow_back),
        ),
        title: const Text('Payment Method'),
      ),
      body: sale == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(AppSpacing.pageMargin),
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(AppSpacing.md),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text('Amount due'),
                        Text(
                          MoneyFormatter.format(total),
                          style: AppTypography.headlineMedium.copyWith(
                            color: scheme.primary,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: AppSpacing.md),
                RadioGroup<String>(
                  groupValue: _method,
                  onChanged: (value) {
                    if (value != null) setState(() => _method = value);
                  },
                  child: Card(
                    child: Column(
                      children: [
                        _PaymentOption(
                          title: 'Cash',
                          subtitle: '(Pay at Counter)',
                          icon: Symbols.payments,
                          selected: _method == 'Cash',
                          onTap: () => setState(() => _method = 'Cash'),
                        ),
                        Divider(height: 1, color: scheme.outlineVariant),
                        _PaymentOption(
                          title: 'M-Pesa',
                          subtitle: '(Pending Provider Verification)',
                          icon: Symbols.smartphone,
                          iconColor: scheme.secondary,
                          selected: _method == 'M-Pesa',
                          onTap: () => setState(() => _method = 'M-Pesa'),
                        ),
                        Divider(height: 1, color: scheme.outlineVariant),
                        _PaymentOption(
                          title: 'Bank Card',
                          subtitle: '(Pending Provider Verification)',
                          icon: Symbols.credit_card,
                          selected: _method == 'Bank Card',
                          onTap: () => setState(() => _method = 'Bank Card'),
                        ),
                      ],
                    ),
                  ),
                ),
                if (_wireMethod == 'cash') ...[
                  const SizedBox(height: AppSpacing.lg),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(AppSpacing.md),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Cash Tendered (TZS)'),
                          const SizedBox(height: AppSpacing.xs),
                          TextField(
                            keyboardType: TextInputType.number,
                            controller: _cashController,
                            onChanged: (_) => setState(() {}),
                          ),
                          const SizedBox(height: AppSpacing.sm),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text('Change due'),
                              Text(
                                MoneyFormatter.format(change < 0 ? 0 : change),
                                style: AppTypography.headlineMedium.copyWith(
                                  color: scheme.onSecondaryContainer,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ],
            ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.pageMargin),
          child: FilledButton(
            onPressed: pos.isLoading
                ? null
                : (_wireMethod == 'cash' && tendered < total ? null : _confirm),
            child: pos.isLoading
                ? const SizedBox(
                    height: 20,
                    width: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Text('Confirm Payment'),
          ),
        ),
      ),
    );
  }
}

class _PaymentOption extends StatelessWidget {
  const _PaymentOption({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.selected,
    required this.onTap,
    this.iconColor,
  });

  final String title;
  final String subtitle;
  final IconData icon;
  final bool selected;
  final VoidCallback onTap;
  final Color? iconColor;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.md),
        child: Row(
          children: [
            Radio<String>(value: title),
            Icon(icon, color: iconColor ?? scheme.primary),
            const SizedBox(width: AppSpacing.md),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: AppTypography.titleMedium),
                  Text(
                    subtitle,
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
    );
  }
}

class ReceiptScreen extends ConsumerWidget {
  const ReceiptScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    final pos = ref.watch(posControllerProvider);
    final receipt = pos.receipt;

    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.pageMargin),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 390),
              child: receipt == null
                  ? const CircularProgressIndicator()
                  : SingleChildScrollView(
                      child: Column(
                        children: [
                          const SizedBox(height: AppSpacing.xl),
                          CircleAvatar(
                            radius: 40,
                            backgroundColor: scheme.secondaryContainer,
                            foregroundColor: scheme.onSecondaryContainer,
                            child: const Icon(
                              Symbols.check_circle,
                              size: 48,
                              fill: 1,
                            ),
                          ),
                          const SizedBox(height: AppSpacing.lg),
                          Text(
                            'Sale Completed!',
                            style: AppTypography.headlineLarge,
                          ),
                          Text(
                            'Thank you for shopping with us',
                            textAlign: TextAlign.center,
                            style: AppTypography.bodyMedium.copyWith(
                              color: scheme.onSurfaceVariant,
                            ),
                          ),
                          const SizedBox(height: AppSpacing.lg),
                          Card(
                            child: Padding(
                              padding: const EdgeInsets.all(AppSpacing.lg),
                              child: Column(
                                children: [
                                  _ReceiptRow(
                                    'Receipt No:',
                                    receipt.receiptNumber,
                                  ),
                                  _ReceiptRow(
                                    'Date:',
                                    receipt.issuedAt == null
                                        ? '-'
                                        : '${receipt.issuedAt}',
                                  ),
                                  _ReceiptRow(
                                    'Employee:',
                                    receipt.cashierName ?? 'Cashier',
                                  ),
                                  const Divider(),
                                  for (final item in receipt.items)
                                    _ReceiptRow(
                                      '${item.productName} x${item.quantity}',
                                      MoneyFormatter.format(item.lineTotal),
                                    ),
                                  if (receipt.discountTotal > 0)
                                    _ReceiptRow(
                                      'Discount:',
                                      '- ${MoneyFormatter.format(receipt.discountTotal)}',
                                    ),
                                  const Divider(),
                                  _ReceiptRow(
                                    'Total:',
                                    MoneyFormatter.format(receipt.grandTotal),
                                    bold: true,
                                  ),
                                  for (final payment in receipt.payments)
                                    _ReceiptRow(
                                      '${payment.method}:',
                                      MoneyFormatter.format(payment.amount),
                                    ),
                                ],
                              ),
                            ),
                          ),
                          const SizedBox(height: AppSpacing.lg),
                          OutlinedButton.icon(
                            onPressed: () {},
                            icon: const Icon(Symbols.print),
                            label: const Text('Print Receipt'),
                          ),
                          const SizedBox(height: AppSpacing.sm),
                          FilledButton(
                            onPressed: () {
                              ref
                                  .read(posControllerProvider.notifier)
                                  .resetAfterReceipt();
                              context.go(AppRoutes.posCheckout);
                            },
                            child: const Text('Done'),
                          ),
                        ],
                      ),
                    ),
            ),
          ),
        ),
      ),
    );
  }
}

class _ReceiptRow extends StatelessWidget {
  const _ReceiptRow(this.label, this.value, {this.bold = false});

  final String label;
  final String value;
  final bool bold;

  @override
  Widget build(BuildContext context) {
    final style = bold ? AppTypography.titleLarge : AppTypography.bodyMedium;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Expanded(child: Text(label, style: style)),
          Text(value, style: style),
        ],
      ),
    );
  }
}

class SyncStatusScreen extends ConsumerStatefulWidget {
  const SyncStatusScreen({super.key});

  @override
  ConsumerState<SyncStatusScreen> createState() => _SyncStatusScreenState();
}

class _SyncStatusScreenState extends ConsumerState<SyncStatusScreen> {
  SyncRunResult? _result;
  bool _running = true;

  @override
  void initState() {
    super.initState();
    Future.microtask(_runSync);
  }

  Future<void> _runSync() async {
    setState(() => _running = true);
    final result = await ref.read(syncServiceProvider).syncPendingSales();
    if (!mounted) return;
    setState(() {
      _result = result;
      _running = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final pendingCount = ref.watch(pendingCountProvider);

    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          onPressed: () => context.go(AppRoutes.posCheckout),
          icon: const Icon(Symbols.arrow_back),
        ),
        title: const Text('Sync Status'),
      ),
      body: Padding(
        padding: const EdgeInsets.all(AppSpacing.pageMargin),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            CircleAvatar(
              radius: 40,
              backgroundColor: scheme.primaryContainer.withValues(alpha: 0.15),
              foregroundColor: scheme.primary,
              child: const Icon(Symbols.cloud_sync, size: 48),
            ),
            const SizedBox(height: AppSpacing.lg),
            Text(
              _running ? 'Synchronization in Progress...' : 'Sync Complete',
              textAlign: TextAlign.center,
              style: AppTypography.headlineMedium,
            ),
            const SizedBox(height: AppSpacing.xs),
            Text(
              _running
                  ? 'Sending queued sales and refreshing server state.'
                  : 'Synced: ${_result?.synced ?? 0} · Conflicts: ${_result?.conflicts ?? 0} · Failed: ${_result?.failed ?? 0}',
              textAlign: TextAlign.center,
              style: AppTypography.bodyMedium.copyWith(
                color: scheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: AppSpacing.lg),
            pendingCount.when(
              data: (count) => LinearProgressIndicator(
                value: _running ? null : (count == 0 ? 1 : null),
                minHeight: 12,
              ),
              loading: () => const LinearProgressIndicator(),
              error: (_, _) => const LinearProgressIndicator(value: 0),
            ),
            const SizedBox(height: AppSpacing.lg),
            OutlinedButton.icon(
              onPressed: _running ? null : _runSync,
              icon: const Icon(Symbols.refresh),
              label: const Text('Sync Again'),
            ),
          ],
        ),
      ),
    );
  }
}
