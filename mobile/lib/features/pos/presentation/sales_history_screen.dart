import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/network/api_endpoints.dart';
import '../../../core/utils/date_formatter.dart';
import '../../../core/utils/money_formatter.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/feedback_views.dart';
import '../../../core/widgets/product_image_thumbnail.dart';
import '../../../core/widgets/status_chip.dart';
import '../../../l10n/generated/app_localizations.dart';
import '../../auth/application/auth_providers.dart';
import '../../auth/application/permission_providers.dart';
import '../../owner/presentation/owner_widgets.dart';
import '../data/pos_models.dart';

/// Displays past sales and allows users with `void_refund_sale` permission (or
/// owners) to void or refund sales with password re-authentication.
class SalesHistoryScreen extends ConsumerStatefulWidget {
  const SalesHistoryScreen({super.key});

  @override
  ConsumerState<SalesHistoryScreen> createState() => _SalesHistoryScreenState();
}

class _SalesHistoryScreenState extends ConsumerState<SalesHistoryScreen> {
  AsyncValue<List<PosSale>> _sales = const AsyncValue.loading();
  String _statusFilter = 'all';

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() => _sales = const AsyncValue.loading());
    try {
      final api = ref.read(apiClientProvider);
      final raw = await api.get<Map<String, dynamic>>(
        ApiEndpoints.sales,
        queryParameters: <String, dynamic>{
          'limit': 50,
          if (_statusFilter != 'all') 'status': _statusFilter,
        },
      );
      final rawItems = raw['items'];
      final items = rawItems is List
          ? rawItems
                .whereType<Map<dynamic, dynamic>>()
                .map(
                  (item) => PosSale.fromJson(Map<String, dynamic>.from(item)),
                )
                .toList(growable: false)
          : const <PosSale>[];
      if (!mounted) return;
      setState(() => _sales = AsyncValue.data(items));
    } catch (error, stack) {
      if (mounted) setState(() => _sales = AsyncValue.error(error, stack));
    }
  }

  Future<void> _openCorrectionSheet(
    PosSale sale, {
    required bool isVoid,
  }) async {
    final saved = await showOwnerSheet<bool>(
      context,
      title: isVoid ? 'Void sale' : 'Refund sale',
      builder: (_) => _SaleCorrectionSheet(sale: sale, isVoid: isVoid),
    );
    if (saved == true && mounted) {
      showOwnerSnackBar(
        context,
        isVoid ? 'Sale voided successfully.' : 'Sale refunded successfully.',
      );
      await _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final l10n = AppLocalizations.of(context);
    final canVoidRefund = ref
        .watch(permissionControllerProvider)
        .canVoidRefundSale;

    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: AppBar(
        leading: IconButton(
          tooltip: 'Back',
          onPressed: () => context.go(AppRoutes.posCheckout),
          icon: const Icon(Symbols.arrow_back),
        ),
        title: Text(l10n.salesHistoryTitle),
        actions: [
          IconButton(
            tooltip: 'Refresh',
            onPressed: _load,
            icon: const Icon(Symbols.refresh),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(
                  AppSpacing.pageMargin,
                  AppSpacing.md,
                  AppSpacing.pageMargin,
                  AppSpacing.sm,
                ),
                child: SizedBox(
                  height: 36,
                  child: ListView(
                    scrollDirection: Axis.horizontal,
                    children: [
                      _filterChip(scheme, 'all', 'All'),
                      _filterChip(scheme, 'completed', 'Completed'),
                      _filterChip(scheme, 'draft', 'Draft'),
                      _filterChip(scheme, 'voided', 'Voided'),
                      _filterChip(scheme, 'refunded', 'Refunded'),
                    ],
                  ),
                ),
              ),
              Expanded(
                child: _sales.when(
                  loading: () => const AppLoadingView(),
                  error: (error, _) =>
                      AppErrorView(message: error.toString(), onRetry: _load),
                  data: (items) {
                    if (items.isEmpty) {
                      return AppEmptyView(
                        icon: Symbols.receipt_long,
                        title: l10n.salesHistoryEmpty,
                        message: l10n.salesHistoryEmptyHint,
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
                          final sale = items[index];
                          return _SaleHistoryCard(
                            sale: sale,
                            canVoidRefund: canVoidRefund,
                            onVoid: () =>
                                _openCorrectionSheet(sale, isVoid: true),
                            onRefund: () =>
                                _openCorrectionSheet(sale, isVoid: false),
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
    );
  }

  Widget _filterChip(ColorScheme scheme, String value, String label) {
    final selected = _statusFilter == value;
    return Padding(
      padding: const EdgeInsets.only(right: AppSpacing.xs),
      child: ChoiceChip(
        label: Text(label),
        selected: selected,
        selectedColor: scheme.primary,
        labelStyle: TextStyle(
          color: selected ? scheme.onPrimary : scheme.onSurfaceVariant,
        ),
        onSelected: (_) {
          if (_statusFilter != value) {
            setState(() => _statusFilter = value);
            _load();
          }
        },
      ),
    );
  }
}

class _SaleHistoryCard extends StatelessWidget {
  const _SaleHistoryCard({
    required this.sale,
    required this.canVoidRefund,
    required this.onVoid,
    required this.onRefund,
  });

  final PosSale sale;
  final bool canVoidRefund;
  final VoidCallback onVoid;
  final VoidCallback onRefund;

  AppStatusTone get _tone {
    switch (sale.status) {
      case 'completed':
        return AppStatusTone.success;
      case 'voided':
      case 'refunded':
        return AppStatusTone.error;
      default:
        return AppStatusTone.warning;
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final canVoid = canVoidRefund && sale.status == 'draft';
    final canRefund = canVoidRefund && sale.status == 'completed';

    return Card(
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
                    sale.saleNumber,
                    style: AppTypography.titleMedium.copyWith(
                      color: scheme.onSurface,
                    ),
                  ),
                ),
                StatusChip(label: sale.status, tone: _tone),
              ],
            ),
            const SizedBox(height: AppSpacing.xs),
            Row(
              children: [
                Text(
                  '${sale.itemCount} items · ${MoneyFormatter.format(sale.grandTotal)}',
                  style: AppTypography.monoSmall.copyWith(
                    color: scheme.onSurface,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const Spacer(),
                Text(
                  DateFormatter.dateTime(sale.createdAt),
                  style: AppTypography.labelSmall.copyWith(
                    color: scheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
            if (sale.items.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              Divider(color: scheme.outlineVariant, height: 1),
              const SizedBox(height: AppSpacing.sm),
              for (final item in sale.items.take(3))
                Padding(
                  padding: const EdgeInsets.only(bottom: AppSpacing.xs),
                  child: Row(
                    children: [
                      ProductImageThumbnail(
                        imageUrl: item.productImageUrl,
                        size: 32,
                        borderRadius: AppRadius.sm,
                      ),
                      const SizedBox(width: AppSpacing.sm),
                      Expanded(
                        child: Text(
                          '${item.productName} × ${item.quantity.toStringAsFixed(item.quantity.truncateToDouble() == item.quantity ? 0 : 2)}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: AppTypography.bodyMedium,
                        ),
                      ),
                      Text(
                        MoneyFormatter.format(item.lineTotal),
                        style: AppTypography.monoSmall,
                      ),
                    ],
                  ),
                ),
            ],
            if (canVoid || canRefund) ...[
              const SizedBox(height: AppSpacing.sm),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  if (canVoid)
                    OutlinedButton.icon(
                      onPressed: onVoid,
                      style: OutlinedButton.styleFrom(
                        foregroundColor: scheme.error,
                      ),
                      icon: const Icon(Symbols.cancel, size: 18),
                      label: const Text('Void sale'),
                    ),
                  if (canRefund)
                    OutlinedButton.icon(
                      onPressed: onRefund,
                      style: OutlinedButton.styleFrom(
                        foregroundColor: scheme.error,
                      ),
                      icon: const Icon(Symbols.undo, size: 18),
                      label: const Text('Refund sale'),
                    ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _SaleCorrectionSheet extends ConsumerStatefulWidget {
  const _SaleCorrectionSheet({required this.sale, required this.isVoid});

  final PosSale sale;
  final bool isVoid;

  @override
  ConsumerState<_SaleCorrectionSheet> createState() =>
      _SaleCorrectionSheetState();
}

class _SaleCorrectionSheetState extends ConsumerState<_SaleCorrectionSheet> {
  final TextEditingController _reasonController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  bool _restock = true;
  bool _submitting = false;
  String? _error;

  @override
  void dispose() {
    _reasonController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final reason = _reasonController.text.trim();
    final password = _passwordController.text;
    if (reason.length < 3) {
      setState(() => _error = 'Enter a reason (at least 3 characters).');
      return;
    }
    if (password.isEmpty) {
      setState(() => _error = 'Enter your password to authorize this action.');
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final reauthToken = await ref
          .read(authControllerProvider.notifier)
          .reauthenticate(password);
      final endpoint = widget.isVoid
          ? ApiEndpoints.saleVoid(widget.sale.id)
          : ApiEndpoints.saleRefund(widget.sale.id);
      await ref
          .read(apiClientProvider)
          .post<Map<String, dynamic>>(
            endpoint,
            headers: <String, String>{'X-Reauth-Token': reauthToken},
            data: <String, dynamic>{'reason': reason, 'restock': _restock},
          );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      if (mounted) {
        setState(() {
          _submitting = false;
          _error = error.toString();
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          '${widget.sale.saleNumber} · ${MoneyFormatter.format(widget.sale.grandTotal)}',
          style: AppTypography.titleMedium.copyWith(color: scheme.onSurface),
        ),
        const SizedBox(height: AppSpacing.md),
        AppTextField(
          controller: _reasonController,
          label: 'Reason *',
          maxLines: 2,
          textCapitalization: TextCapitalization.sentences,
        ),
        const SizedBox(height: AppSpacing.sm),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Return items to stock'),
          value: _restock,
          onChanged: (value) => setState(() => _restock = value),
        ),
        const SizedBox(height: AppSpacing.sm),
        AppTextField(
          controller: _passwordController,
          label: 'Your password (required)',
          obscureText: true,
        ),
        if (_error != null) ...[
          const SizedBox(height: AppSpacing.sm),
          Text(
            _error!,
            style: AppTypography.bodyMedium.copyWith(color: scheme.error),
          ),
        ],
        const SizedBox(height: AppSpacing.md),
        AppButton(
          label: _submitting
              ? 'Processing...'
              : widget.isVoid
              ? 'Confirm void'
              : 'Confirm refund',
          variant: AppButtonVariant.danger,
          onPressed: _submitting ? null : _submit,
        ),
      ],
    );
  }
}
