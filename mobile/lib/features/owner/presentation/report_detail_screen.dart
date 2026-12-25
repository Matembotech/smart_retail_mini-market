import 'package:flutter_riverpod/flutter_riverpod.dart';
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
import '../data/owner_models.dart';
import '../data/owner_repository.dart';
import 'owner_navigation.dart';
import 'owner_widgets.dart';

Map<String, dynamic> _map(Object? value) =>
    value is Map ? Map<String, dynamic>.from(value) : const <String, dynamic>{};

List<Map<String, dynamic>> _mapList(Object? value) {
  if (value is! List) return const <Map<String, dynamic>>[];
  return value
      .whereType<Map>()
      .map((item) => Map<String, dynamic>.from(item))
      .toList(growable: false);
}

String _text(Object? value) => value?.toString() ?? '';

String _humanize(String value) {
  if (value.isEmpty) return value;
  final cleaned = value.replaceAll('_', ' ');
  return '${cleaned[0].toUpperCase()}${cleaned.substring(1)}';
}

class ReportDetailScreen extends ConsumerStatefulWidget {
  const ReportDetailScreen({super.key, required this.reportId});

  final String reportId;

  @override
  ConsumerState<ReportDetailScreen> createState() => _ReportDetailScreenState();
}

class _ReportDetailScreenState extends ConsumerState<ReportDetailScreen> {
  AsyncValue<MonthlyReportDetail> _detail = const AsyncValue.loading();
  bool _retrying = false;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() => _detail = const AsyncValue.loading());
    if (widget.reportId.isEmpty) {
      setState(
        () => _detail = AsyncValue.error(
          'Missing report reference.',
          StackTrace.current,
        ),
      );
      return;
    }
    try {
      final detail = await ref
          .read(ownerRepositoryProvider)
          .monthlyReport(widget.reportId);
      if (mounted) setState(() => _detail = AsyncValue.data(detail));
    } catch (error, stack) {
      if (mounted) setState(() => _detail = AsyncValue.error(error, stack));
    }
  }

  Future<void> _retry() async {
    setState(() => _retrying = true);
    try {
      final detail = await ref
          .read(ownerRepositoryProvider)
          .retryMonthlyReport(widget.reportId);
      if (!mounted) return;
      setState(() => _detail = AsyncValue.data(detail));
      showOwnerSnackBar(
        context,
        detail.report.isFailed
            ? 'Retry finished but the report still failed. Review the error below.'
            : 'Report retried. Pull to refresh for the latest status.',
      );
    } catch (error) {
      if (!mounted) return;
      showOwnerSnackBar(context, error.toString());
    } finally {
      if (mounted) setState(() => _retrying = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final report = _detail.value?.report;
    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: OwnerPageHeader(
        title: report?.periodLabel ?? 'Monthly report',
        subtitle: 'Owner insights',
        backRoute: AppRoutes.reports,
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: _detail.when(
            loading: () => const AppLoadingView(),
            error: (error, _) =>
                AppErrorView(message: error.toString(), onRetry: _load),
            data: _buildContent,
          ),
        ),
      ),
    );
  }

  Widget _buildContent(MonthlyReportDetail detail) {
    final scheme = Theme.of(context).colorScheme;
    final report = detail.report;
    final content = detail.content;
    final error = report.lastError ?? report.lastDeliveryError;
    final canRetry = report.isFailed || report.deliveryStatus == 'failed';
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
                          report.periodLabel,
                          style: AppTypography.titleLarge.copyWith(
                            color: scheme.onSurface,
                          ),
                        ),
                      ),
                      const SizedBox(width: AppSpacing.sm),
                      StatusChip(
                        label: report.statusLabel,
                        tone: reportStatusTone(report.status),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  _MetricRow(label: 'Delivery', value: report.deliveryLabel),
                  _MetricRow(
                    label: 'Email requested',
                    value: report.sendEmail ? 'Yes' : 'No',
                  ),
                  _MetricRow(
                    label: 'Generated',
                    value: report.generatedAt == null
                        ? '—'
                        : DateFormatter.dateTime(report.generatedAt),
                  ),
                  if (error != null) ...[
                    const SizedBox(height: AppSpacing.sm),
                    OwnerErrorBanner(message: error),
                  ],
                  if (canRetry) ...[
                    const SizedBox(height: AppSpacing.md),
                    AppButton(
                      label: 'Retry report',
                      icon: Symbols.refresh,
                      variant: AppButtonVariant.secondary,
                      isLoading: _retrying,
                      onPressed: _retrying ? null : _retry,
                    ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          if (content == null)
            OwnerInfoBanner(
              icon: report.isFailed ? Symbols.error : Symbols.schedule,
              message: report.isFailed
                  ? 'No report content was produced. Retry the report or review the error above.'
                  : 'Report content is not available yet. Pull to refresh once generation completes.',
            )
          else
            ..._buildSections(content),
          const SizedBox(height: AppSpacing.xl),
        ],
      ),
    );
  }

  List<Widget> _buildSections(Map<String, dynamic> content) {
    final widgets = <Widget>[];
    final reportMeta = _map(content['report']);
    final period = _map(reportMeta['period']);
    final businessName = _text(reportMeta['business_name']);
    final generatedAt = _text(reportMeta['generated_at']);
    if (businessName.isNotEmpty || generatedAt.isNotEmpty) {
      widgets.addAll([
        OwnerInfoBanner(
          icon: Symbols.storefront,
          message: [
            if (businessName.isNotEmpty) businessName,
            if (period['label'] != null && _text(period['label']).isNotEmpty)
              _text(period['label']),
            if (generatedAt.isNotEmpty)
              'Generated ${DateFormatter.dateTime(generatedAt)}',
          ].join(' · '),
        ),
        const SizedBox(height: AppSpacing.md),
      ]);
    }

    final sales = _map(content['sales']);
    final profitability = _map(content['profitability']);
    if (sales.isNotEmpty || profitability.isNotEmpty) {
      widgets.addAll([
        _SectionCard(
          title: 'Sales & profitability',
          icon: Symbols.point_of_sale,
          children: [
            _MetricRow(
              label: 'Net sales',
              value: MoneyFormatter.format(sales['net_sales']),
              emphasis: true,
            ),
            _MetricRow(
              label: 'Gross sales',
              value: MoneyFormatter.format(sales['gross_sales']),
            ),
            _MetricRow(
              label: 'Discounts',
              value: MoneyFormatter.format(sales['discounts']),
            ),
            _MetricRow(
              label: 'Refunds',
              value: MoneyFormatter.format(sales['refunds']),
            ),
            _MetricRow(
              label: 'Voids',
              value: MoneyFormatter.format(sales['voids']),
            ),
            _MetricRow(
              label: 'Completed transactions',
              value: _text(sales['completed_transactions'] ?? '0'),
            ),
            _MetricRow(
              label: 'Refunded / voided transactions',
              value:
                  '${_text(sales['refunded_transactions'] ?? '0')} / ${_text(sales['voided_transactions'] ?? '0')}',
            ),
            if (profitability.isNotEmpty) ...[
              const Divider(height: AppSpacing.lg),
              _MetricRow(
                label: 'Cost of goods sold',
                value: MoneyFormatter.format(
                  profitability['cost_of_goods_sold'],
                ),
              ),
              _MetricRow(
                label: 'Estimated gross margin',
                value: MoneyFormatter.format(
                  profitability['estimated_gross_margin'],
                ),
                emphasis: true,
              ),
            ],
          ],
        ),
        const SizedBox(height: AppSpacing.md),
      ]);
    }

    final stock = _map(content['stock']);
    final movements = _map(stock['movements_in_period']);
    final closingSnapshot = _mapList(stock['closing_snapshot']);
    if (stock.isNotEmpty) {
      widgets.addAll([
        _SectionCard(
          title: 'Stock movement',
          icon: Symbols.warehouse,
          children: [
            _MetricRow(
              label: 'Receipts (base units)',
              value: formatQuantity(movements['receipts_base_qty']),
            ),
            _MetricRow(
              label: 'Sales deductions (base units)',
              value: formatQuantity(movements['sales_deductions_base_qty']),
            ),
            _MetricRow(
              label: 'Adjustments net (base units)',
              value: formatQuantity(movements['adjustments_net_base_qty']),
            ),
            _MetricRow(
              label: 'Refunds (base units)',
              value: formatQuantity(movements['refunds_base_qty']),
            ),
            _MetricRow(
              label: 'Closing stock products',
              value: '${closingSnapshot.length}',
            ),
            if (closingSnapshot.isNotEmpty) ...[
              const Divider(height: AppSpacing.lg),
              for (final product in closingSnapshot)
                _MetricRow(
                  label:
                      '${_text(product['product_name'])} (${formatQuantity(product['base_quantity'])} ${_text(product['base_unit_symbol'])})',
                  value: MoneyFormatter.format(product['estimated_value']),
                ),
            ],
          ],
        ),
        const SizedBox(height: AppSpacing.md),
      ]);
    }

    final payments = _map(content['payments']);
    final paymentRows = _mapList(payments['by_method_and_status']);
    if (payments.isNotEmpty) {
      widgets.addAll([
        _SectionCard(
          title: 'Payments',
          icon: Symbols.payments,
          children: [
            _MetricRow(
              label: 'Confirmed total',
              value: MoneyFormatter.format(payments['confirmed_total']),
              emphasis: true,
            ),
            _MetricRow(
              label: 'Pending total',
              value: MoneyFormatter.format(payments['pending_total']),
            ),
            for (final payment in paymentRows)
              _MetricRow(
                label:
                    '${_humanize(_text(payment['method']))} · ${_humanize(_text(payment['status']))} (${_text(payment['transaction_count'] ?? '0')})',
                value: MoneyFormatter.format(payment['total_amount']),
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.md),
      ]);
    }

    final topProducts = _mapList(content['top_selling_products']);
    if (topProducts.isNotEmpty) {
      widgets.addAll([
        _SectionCard(
          title: 'Top selling products',
          icon: Symbols.trending_up,
          children: [
            for (final product in topProducts)
              _MetricRow(
                label:
                    '${_text(product['product_name'])} · ${formatQuantity(product['quantity_sold'])} sold',
                value: MoneyFormatter.format(product['revenue']),
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.md),
      ]);
    }

    final categories = _mapList(content['category_performance']);
    if (categories.isNotEmpty) {
      widgets.addAll([
        _SectionCard(
          title: 'Category performance',
          icon: Symbols.category,
          children: [
            for (final category in categories)
              _MetricRow(
                label:
                    '${_text(category['category_name'])} · ${formatQuantity(category['base_quantity_sold'])} base units',
                value: MoneyFormatter.format(category['revenue']),
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.md),
      ]);
    }

    final purchases = _map(content['purchases']);
    final purchasesBySupplier = _mapList(purchases['by_supplier']);
    if (purchases.isNotEmpty) {
      widgets.addAll([
        _SectionCard(
          title: 'Purchases',
          icon: Symbols.shopping_cart,
          children: [
            _MetricRow(
              label:
                  'Purchase orders (${_text(purchases['purchase_count'] ?? '0')})',
              value: MoneyFormatter.format(purchases['total_cost']),
              emphasis: true,
            ),
            for (final supplier in purchasesBySupplier)
              _MetricRow(
                label:
                    '${_text(supplier['supplier_name'])} (${_text(supplier['purchase_count'] ?? '0')})',
                value: MoneyFormatter.format(supplier['total_cost']),
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.md),
      ]);
    }

    final expenses = _map(content['expenses']);
    final expensesByCategory = _mapList(expenses['by_category']);
    if (expenses.isNotEmpty) {
      widgets.addAll([
        _SectionCard(
          title: 'Expenses',
          icon: Symbols.receipt_long,
          children: [
            _MetricRow(
              label:
                  'Recorded expenses (${_text(expenses['expense_count'] ?? '0')})',
              value: MoneyFormatter.format(expenses['total_amount']),
              emphasis: true,
            ),
            for (final category in expensesByCategory)
              _MetricRow(
                label:
                    '${_text(category['category_name'])} (${_text(category['expense_count'] ?? '0')})',
                value: MoneyFormatter.format(category['total_amount']),
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.md),
      ]);
    }

    final employees = _mapList(content['employee_activity']);
    if (employees.isNotEmpty) {
      widgets.addAll([
        _SectionCard(
          title: 'Employee activity',
          icon: Symbols.group,
          children: [
            for (final employee in employees)
              _MetricRow(
                label:
                    '${_text(employee['employee_name'])} · ${_text(employee['sales_count'] ?? '0')} sales, ${_text(employee['void_count'] ?? '0')} voids, ${_text(employee['refund_count'] ?? '0')} refunds',
                value: MoneyFormatter.format(employee['net_sales']),
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.md),
      ]);
    }

    final exceptions = _map(content['exception_summary']);
    if (exceptions.isNotEmpty) {
      widgets.add(
        _SectionCard(
          title: 'Exception summary',
          icon: Symbols.report_problem,
          children: [
            for (final entry in exceptions.entries)
              _MetricRow(
                label: _humanize(entry.key),
                value: _text(entry.value),
              ),
          ],
        ),
      );
    }

    return widgets;
  }
}

class _SectionCard extends StatelessWidget {
  const _SectionCard({
    required this.title,
    required this.icon,
    required this.children,
  });

  final String title;
  final IconData icon;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Icon(icon, size: 20, color: scheme.primary),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Text(
                    title,
                    style: AppTypography.titleMedium.copyWith(
                      color: scheme.onSurface,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.sm),
            ...children,
          ],
        ),
      ),
    );
  }
}

class _MetricRow extends StatelessWidget {
  const _MetricRow({
    required this.label,
    required this.value,
    this.emphasis = false,
  });

  final String label;
  final String value;
  final bool emphasis;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Text(
              label,
              style:
                  (emphasis
                          ? AppTypography.titleMedium
                          : AppTypography.bodyMedium)
                      .copyWith(
                        color: emphasis
                            ? scheme.onSurface
                            : scheme.onSurfaceVariant,
                      ),
            ),
          ),
          const SizedBox(width: AppSpacing.sm),
          Text(
            value,
            textAlign: TextAlign.end,
            style:
                (emphasis ? AppTypography.monoMedium : AppTypography.monoSmall)
                    .copyWith(
                      color: scheme.onSurface,
                      fontWeight: emphasis ? FontWeight.w600 : FontWeight.w400,
                    ),
          ),
        ],
      ),
    );
  }
}
