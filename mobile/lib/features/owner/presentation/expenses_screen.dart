import 'package:flutter_riverpod/flutter_riverpod.dart';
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
import '../../auth/application/permission_providers.dart';
import '../../employee/presentation/employee_navigation.dart';
import '../../employee/presentation/employee_state_screens.dart';
import '../data/owner_models.dart';
import '../data/owner_repository.dart';
import 'owner_navigation.dart';
import 'owner_widgets.dart';

class ExpensesScreen extends ConsumerStatefulWidget {
  const ExpensesScreen({super.key, this.employeeMode = false});

  final bool employeeMode;

  @override
  ConsumerState<ExpensesScreen> createState() => _ExpensesScreenState();
}

class _ExpensesScreenState extends ConsumerState<ExpensesScreen> {
  AsyncValue<_ExpensesData> _data = const AsyncValue.loading();

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() => _data = const AsyncValue.loading());
    try {
      final repository = ref.read(ownerRepositoryProvider);
      final expenses = await repository.expenses(limit: 50);
      final summary = await repository.expenseSummary();
      final categories = await repository.expenseCategories();
      if (!mounted) return;
      setState(
        () => _data = AsyncValue.data(
          _ExpensesData(
            expenses: expenses,
            summary: summary,
            categories: categories,
          ),
        ),
      );
    } catch (error, stack) {
      if (mounted) setState(() => _data = AsyncValue.error(error, stack));
    }
  }

  Future<void> _showAddExpense(List<ExpenseCategory> categories) async {
    final saved = await showOwnerSheet<bool>(
      context,
      title: 'Add expense',
      builder: (sheetContext) => _AddExpenseSheet(
        categories: categories
            .where((category) => category.isActive)
            .toList(growable: false),
      ),
    );
    if (saved == true && mounted) {
      showOwnerSnackBar(context, 'Expense recorded.');
      await _load();
    }
  }

  Future<void> _showAddCategory() async {
    final saved = await showOwnerSheet<bool>(
      context,
      title: 'Add expense category',
      builder: (sheetContext) => const _AddExpenseCategorySheet(),
    );
    if (saved == true && mounted) {
      showOwnerSnackBar(context, 'Expense category created.');
      await _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final permissions = ref.watch(permissionControllerProvider);
    final canRecordExpense = permissions.canAccessExpenses;
    final canAddCategory = permissions.canManageExpenseCategories;
    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: widget.employeeMode
          ? AppBar(
              title: const Text('Expenses'),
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
          : const OwnerPageHeader(
              title: 'Expenses',
              subtitle: 'Operating costs',
              backRoute: AppRoutes.ownerMore,
            ),
      body: Column(
        children: [
          if (widget.employeeMode) const EmployeePermissionSyncBanner(),
          Expanded(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 390),
                child: _data.when(
                  loading: () => const AppLoadingView(),
                  error: (error, _) =>
                      AppErrorView(message: error.toString(), onRetry: _load),
                  data: (data) => RefreshIndicator(
                    onRefresh: () async {
                      if (widget.employeeMode) {
                        await ref
                            .read(permissionControllerProvider.notifier)
                            .refresh(force: true);
                      }
                      await _load();
                    },
                    child: ListView(
                      padding: const EdgeInsets.all(AppSpacing.pageMargin),
                      children: [
                        Card(
                          margin: EdgeInsets.zero,
                          color: scheme.primary,
                          child: Padding(
                            padding: const EdgeInsets.all(AppSpacing.lg),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Total expenses',
                                  style: AppTypography.labelMedium.copyWith(
                                    color: scheme.onPrimary.withValues(
                                      alpha: 0.8,
                                    ),
                                  ),
                                ),
                                const SizedBox(height: AppSpacing.xs),
                                Text(
                                  MoneyFormatter.format(
                                    data.summary.totalAmount,
                                  ),
                                  style: AppTypography.headlineLarge.copyWith(
                                    color: scheme.onPrimary,
                                  ),
                                ),
                                const SizedBox(height: AppSpacing.xs),
                                Text(
                                  '${data.summary.expenseCount} recorded expenses',
                                  style: AppTypography.bodyMedium.copyWith(
                                    color: scheme.onPrimary.withValues(
                                      alpha: 0.8,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                        if (canRecordExpense || canAddCategory) ...[
                          const SizedBox(height: AppSpacing.md),
                          Row(
                            children: [
                              if (canRecordExpense)
                                Expanded(
                                  child: AppButton(
                                    label: 'Add expense',
                                    icon: Symbols.add,
                                    onPressed: () =>
                                        _showAddExpense(data.categories),
                                  ),
                                ),
                              if (canRecordExpense && canAddCategory)
                                const SizedBox(width: AppSpacing.sm),
                              if (canAddCategory)
                                Expanded(
                                  child: AppButton(
                                    label: 'Add category',
                                    icon: Symbols.category,
                                    variant: AppButtonVariant.secondary,
                                    onPressed: _showAddCategory,
                                  ),
                                ),
                            ],
                          ),
                        ],
                        const SizedBox(height: AppSpacing.lg),
                        Text(
                          'Recent expenses',
                          style: AppTypography.titleLarge.copyWith(
                            color: scheme.onSurface,
                          ),
                        ),
                        const SizedBox(height: AppSpacing.sm),
                        if (data.expenses.isEmpty)
                          Card(
                            margin: EdgeInsets.zero,
                            child: Padding(
                              padding: const EdgeInsets.all(AppSpacing.xl),
                              child: Column(
                                children: [
                                  Icon(
                                    Symbols.receipt_long,
                                    size: 32,
                                    color: scheme.onSurfaceVariant,
                                  ),
                                  const SizedBox(height: AppSpacing.sm),
                                  Text(
                                    'No expenses yet',
                                    style: AppTypography.titleMedium.copyWith(
                                      color: scheme.onSurface,
                                    ),
                                  ),
                                  const SizedBox(height: AppSpacing.xs),
                                  Text(
                                    'Operating expenses recorded from the app or web appear here.',
                                    textAlign: TextAlign.center,
                                    style: AppTypography.bodyMedium.copyWith(
                                      color: scheme.onSurfaceVariant,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          )
                        else
                          for (final expense in data.expenses) ...[
                            _ExpenseCard(expense: expense),
                            const SizedBox(height: AppSpacing.sm),
                          ],
                        const SizedBox(height: AppSpacing.xl),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
      bottomNavigationBar: widget.employeeMode
          ? const EmployeeBottomNavigation(
              currentRoute: AppRoutes.employeeExpenses,
            )
          : null,
    );
  }
}

class _ExpensesData {
  const _ExpensesData({
    required this.expenses,
    required this.summary,
    required this.categories,
  });

  final List<Expense> expenses;
  final ExpenseSummary summary;
  final List<ExpenseCategory> categories;
}

class _ExpenseCard extends StatelessWidget {
  const _ExpenseCard({required this.expense});

  final Expense expense;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final meta = [
      DateFormatter.dateTime(expense.spentAt),
      if (expense.recordedByName != null) expense.recordedByName!,
    ].join(' · ');
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.sm,
                    vertical: AppSpacing.xs,
                  ),
                  decoration: BoxDecoration(
                    color: scheme.surfaceContainer,
                    borderRadius: BorderRadius.circular(AppRadius.full),
                  ),
                  child: Text(
                    expense.categoryName,
                    style: AppTypography.labelSmall.copyWith(
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
                ),
                const Spacer(),
                Text(
                  MoneyFormatter.format(expense.amount),
                  style: AppTypography.monoMedium.copyWith(
                    color: scheme.onSurface,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.sm),
            Text(
              expense.description,
              style: AppTypography.bodyLarge.copyWith(color: scheme.onSurface),
            ),
            const SizedBox(height: AppSpacing.xs),
            Text(
              meta,
              style: AppTypography.labelSmall.copyWith(
                color: scheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _AddExpenseSheet extends ConsumerStatefulWidget {
  const _AddExpenseSheet({required this.categories});

  final List<ExpenseCategory> categories;

  @override
  ConsumerState<_AddExpenseSheet> createState() => _AddExpenseSheetState();
}

class _AddExpenseSheetState extends ConsumerState<_AddExpenseSheet> {
  final TextEditingController _amountController = TextEditingController();
  final TextEditingController _descriptionController = TextEditingController();
  String? _categoryId;
  DateTime? _spentAt;
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _amountController.dispose();
    _descriptionController.dispose();
    super.dispose();
  }

  Future<void> _pickDate() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _spentAt ?? now,
      firstDate: DateTime(2000),
      lastDate: DateTime(2100),
    );
    if (picked != null && mounted) {
      setState(() => _spentAt = picked);
    }
  }

  Future<void> _submit() async {
    final categoryId = _categoryId;
    final amount = normalizeDecimalInput(_amountController.text);
    final description = _descriptionController.text.trim();
    if (categoryId == null) {
      setState(() => _error = 'Choose a category.');
      return;
    }
    final value = MoneyFormatter.toDouble(amount);
    if (amount.isEmpty || value == null || value <= 0) {
      setState(() => _error = 'Enter an amount greater than zero.');
      return;
    }
    if (description.length < 3) {
      setState(
        () => _error = 'A description is required (at least 3 characters).',
      );
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await ref
          .read(ownerRepositoryProvider)
          .createExpense(
            categoryId: categoryId,
            amount: amount,
            description: description,
            spentAt: _spentAt,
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
    final scheme = Theme.of(context).colorScheme;
    if (widget.categories.isEmpty) {
      return const OwnerInfoBanner(
        icon: Symbols.category,
        message: 'No active expense categories. Add a category first, then record the expense.',
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        OwnerLabeledField(
          label: 'Category *',
          child: DropdownButtonFormField<String>(
            initialValue: _categoryId,
            isExpanded: true,
            decoration: const InputDecoration(hintText: 'Select a category'),
            items: [
              for (final category in widget.categories)
                DropdownMenuItem(
                  value: category.id,
                  child: Text(category.name, overflow: TextOverflow.ellipsis),
                ),
            ],
            onChanged: (value) => setState(() => _categoryId = value),
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Amount (TZS) *',
          child: AppTextField(
            controller: _amountController,
            hintText: 'e.g. 25000',
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Description *',
          child: AppTextField(
            controller: _descriptionController,
            hintText: 'e.g. Shop electricity token',
            maxLines: 2,
            textCapitalization: TextCapitalization.sentences,
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Date',
          child: OutlinedButton.icon(
            onPressed: _pickDate,
            style: OutlinedButton.styleFrom(
              alignment: AlignmentDirectional.centerStart,
              padding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.md,
                vertical: AppSpacing.md,
              ),
            ),
            icon: const Icon(Symbols.event, size: 18),
            label: Text(
              _spentAt == null
                  ? 'Today (default)'
                  : DateFormatter.date(_spentAt),
              style: AppTypography.bodyMedium.copyWith(color: scheme.onSurface),
            ),
          ),
        ),
        if (_error != null) ...[
          const SizedBox(height: AppSpacing.md),
          OwnerErrorBanner(message: _error!),
        ],
        const SizedBox(height: AppSpacing.lg),
        AppButton(
          label: 'Save expense',
          isLoading: _saving,
          onPressed: _saving ? null : _submit,
        ),
      ],
    );
  }
}

class _AddExpenseCategorySheet extends ConsumerStatefulWidget {
  const _AddExpenseCategorySheet();

  @override
  ConsumerState<_AddExpenseCategorySheet> createState() =>
      _AddExpenseCategorySheetState();
}

class _AddExpenseCategorySheetState
    extends ConsumerState<_AddExpenseCategorySheet> {
  final TextEditingController _nameController = TextEditingController();
  final TextEditingController _descriptionController = TextEditingController();
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _nameController.dispose();
    _descriptionController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final name = _nameController.text.trim();
    if (name.length < 2) {
      setState(() => _error = 'Enter a category name (at least 2 characters).');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await ref
          .read(ownerRepositoryProvider)
          .createExpenseCategory(
            name: name,
            description: _descriptionController.text,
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
        OwnerLabeledField(
          label: 'Category name *',
          child: AppTextField(
            controller: _nameController,
            hintText: 'e.g. Utilities',
            textCapitalization: TextCapitalization.words,
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        OwnerLabeledField(
          label: 'Description',
          child: AppTextField(
            controller: _descriptionController,
            hintText: 'Optional',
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
          label: 'Create category',
          isLoading: _saving,
          onPressed: _saving ? null : _submit,
        ),
      ],
    );
  }
}
