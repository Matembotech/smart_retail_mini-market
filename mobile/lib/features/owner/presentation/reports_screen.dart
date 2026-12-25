import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/utils/date_formatter.dart';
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

const _monthNames = <String>[
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

class ReportsScreen extends ConsumerStatefulWidget {
  const ReportsScreen({super.key, this.employeeMode = false});

  final bool employeeMode;

  @override
  ConsumerState<ReportsScreen> createState() => _ReportsScreenState();
}

class _ReportsScreenState extends ConsumerState<ReportsScreen> {
  AsyncValue<List<MonthlyReport>> _reports = const AsyncValue.loading();

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() => _reports = const AsyncValue.loading());
    try {
      final reports = await ref.read(ownerRepositoryProvider).monthlyReports();
      if (mounted) setState(() => _reports = AsyncValue.data(reports));
    } catch (error, stack) {
      if (mounted) setState(() => _reports = AsyncValue.error(error, stack));
    }
  }

  Future<void> _openGenerateSheet() async {
    final now = DateTime.now();
    final generated = await showOwnerSheet<MonthlyReport>(
      context,
      title: 'Generate monthly report',
      builder: (sheetContext) =>
          _GenerateReportSheet(initialYear: now.year, initialMonth: now.month),
    );
    if (generated == null || !mounted) return;
    final message = switch (generated) {
      _ when generated.isFailed =>
        'Report generation failed. Open it to review the error.',
      _ when generated.isCompleted =>
        'Report for ${generated.periodLabel} is already available.',
      _ =>
        'Report for ${generated.periodLabel} is queued. Refresh shortly to view it.',
    };
    showOwnerSnackBar(context, message);
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final canGenerate = ref.watch(permissionControllerProvider).canGenerateReports;
    final reports = _reports.value ?? const <MonthlyReport>[];
    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: widget.employeeMode
          ? AppBar(
              title: const Text('Reports'),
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
              title: 'Monthly reports',
              subtitle: _reports.hasValue
                  ? '${reports.length} reports'
                  : 'Owner insights',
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
                    if (canGenerate)
                      Padding(
                        padding: const EdgeInsets.fromLTRB(
                          AppSpacing.pageMargin,
                          AppSpacing.lg,
                          AppSpacing.pageMargin,
                          AppSpacing.md,
                        ),
                        child: AppButton(
                          label: 'Generate report',
                          icon: Symbols.summarize,
                          onPressed: _openGenerateSheet,
                        ),
                      ),
                    Expanded(
                      child: _reports.when(
                        loading: () => const AppLoadingView(),
                        error: (error, _) => AppErrorView(
                          message: error.toString(),
                          onRetry: _load,
                        ),
                        data: (items) {
                          if (items.isEmpty) {
                            return const AppEmptyView(
                              icon: Symbols.assessment,
                              title: 'No reports yet',
                              message:
                                  'Generate a monthly report on demand here, or wait for the automatic month-end report.',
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
                                final report = items[index];
                                return _ReportCard(
                                  report: report,
                                  onTap: () => context.push(
                                    AppRoutes.reportDetailPath(report.id),
                                  ),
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
              currentRoute: AppRoutes.employeeReports,
            )
          : null,
    );
  }
}

class _ReportCard extends StatelessWidget {
  const _ReportCard({required this.report, required this.onTap});

  final MonthlyReport report;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final error = report.lastError ?? report.lastDeliveryError;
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
                      report.periodLabel,
                      style: AppTypography.titleMedium.copyWith(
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
              Row(
                children: [
                  Expanded(
                    child: Text(
                      'Delivery: ${report.deliveryLabel}',
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                  Icon(Symbols.chevron_right, color: scheme.onSurfaceVariant),
                ],
              ),
              const SizedBox(height: AppSpacing.xs),
              Text(
                report.generatedAt == null
                    ? 'Not generated yet'
                    : 'Generated ${DateFormatter.dateTime(report.generatedAt)}',
                style: AppTypography.labelSmall.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
              if (error != null) ...[
                const SizedBox(height: AppSpacing.xs),
                Text(
                  error,
                  style: AppTypography.bodyMedium.copyWith(color: scheme.error),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _GenerateReportSheet extends ConsumerStatefulWidget {
  const _GenerateReportSheet({
    required this.initialYear,
    required this.initialMonth,
  });

  final int initialYear;
  final int initialMonth;

  @override
  ConsumerState<_GenerateReportSheet> createState() =>
      _GenerateReportSheetState();
}

class _GenerateReportSheetState extends ConsumerState<_GenerateReportSheet> {
  late final TextEditingController _yearController;
  late int _month;
  bool _sendEmail = true;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _yearController = TextEditingController(text: '${widget.initialYear}');
    _month = widget.initialMonth;
  }

  @override
  void dispose() {
    _yearController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final year = int.tryParse(_yearController.text.trim());
    if (year == null || year < 2000 || year > 2100) {
      setState(() => _error = 'Enter a year between 2000 and 2100.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final report = await ref
          .read(ownerRepositoryProvider)
          .generateMonthlyReport(
            year: year,
            month: _month,
            sendEmail: _sendEmail,
          );
      if (!mounted) return;
      Navigator.of(context).pop(report);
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
        const OwnerInfoBanner(
          icon: Symbols.assessment,
          message: 'Reports are computed from sales, stock, payments, purchases, expenses and employee activity for the chosen month.',
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Year *',
          child: AppTextField(
            controller: _yearController,
            hintText: 'e.g. 2026',
            keyboardType: TextInputType.number,
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Month *',
          child: DropdownButtonFormField<int>(
            initialValue: _month,
            isExpanded: true,
            items: [
              for (var month = 1; month <= 12; month++)
                DropdownMenuItem(
                  value: month,
                  child: Text(_monthNames[month - 1]),
                ),
            ],
            onChanged: (value) {
              if (value != null) setState(() => _month = value);
            },
          ),
        ),
        const SizedBox(height: AppSpacing.sm),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Email the report to the owner'),
          value: _sendEmail,
          onChanged: (value) => setState(() => _sendEmail = value),
        ),
        if (_error != null) ...[
          const SizedBox(height: AppSpacing.md),
          OwnerErrorBanner(message: _error!),
        ],
        const SizedBox(height: AppSpacing.lg),
        AppButton(
          label: 'Generate report',
          isLoading: _saving,
          onPressed: _saving ? null : _submit,
        ),
      ],
    );
  }
}
