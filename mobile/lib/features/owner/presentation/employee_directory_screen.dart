import 'package:go_router/go_router.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import 'owner_navigation.dart';
import '../../auth/domain/auth_models.dart';
import '../data/owner_repository.dart';

class EmployeeDirectoryScreen extends ConsumerStatefulWidget {
  const EmployeeDirectoryScreen({super.key});

  @override
  ConsumerState<EmployeeDirectoryScreen> createState() =>
      _EmployeeDirectoryScreenState();
}

class _EmployeeDirectoryScreenState
    extends ConsumerState<EmployeeDirectoryScreen> {
  String _query = '';
  AsyncValue<List<AppUser>> _employees = const AsyncValue.loading();

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    setState(() => _employees = const AsyncValue.loading());
    try {
      final employees = await ref.read(ownerRepositoryProvider).employees();
      if (mounted) setState(() => _employees = AsyncValue.data(employees));
    } catch (error, stack) {
      if (mounted) setState(() => _employees = AsyncValue.error(error, stack));
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final source = _employees.value ?? const <AppUser>[];
    final employees = source.where((employee) {
      final query = _query.trim().toLowerCase();
      return query.isEmpty ||
          employee.fullName.toLowerCase().contains(query) ||
          (employee.username ?? '').toLowerCase().contains(query);
    }).toList();

    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: const OwnerPageHeader(title: 'Employees', subtitle: 'Owner Only'),
      bottomNavigationBar: const OwnerBottomNavigation(selectedIndex: 1),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(
                  AppSpacing.pageMargin,
                  AppSpacing.lg,
                  AppSpacing.pageMargin,
                  AppSpacing.md,
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: TextField(
                        onChanged: (value) => setState(() => _query = value),
                        decoration: const InputDecoration(
                          hintText: 'Search employee...',
                          prefixIcon: Icon(Symbols.search),
                        ),
                      ),
                    ),
                    const SizedBox(width: AppSpacing.sm),
                    SizedBox(
                      width: 48,
                      height: 48,
                      child: FilledButton(
                        onPressed: () => context.go(AppRoutes.addEmployee),
                        style: FilledButton.styleFrom(
                          padding: EdgeInsets.zero,
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(AppRadius.md),
                          ),
                        ),
                        child: const Icon(Symbols.add),
                      ),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: _employees.isLoading
                    ? const Center(child: CircularProgressIndicator())
                    : _employees.hasError
                    ? Center(
                        child: TextButton(
                          onPressed: _load,
                          child: const Text('Retry loading employees'),
                        ),
                      )
                    : employees.isEmpty
                    ? Center(
                        child: Text(
                          'No employees found',
                          style: AppTypography.bodyMedium.copyWith(
                            color: scheme.onSurfaceVariant,
                          ),
                        ),
                      )
                    : ListView.separated(
                        padding: const EdgeInsets.fromLTRB(
                          AppSpacing.pageMargin,
                          0,
                          AppSpacing.pageMargin,
                          AppSpacing.lg,
                        ),
                        itemCount: employees.length,
                        separatorBuilder: (context, index) =>
                            const SizedBox(height: AppSpacing.sm),
                        itemBuilder: (context, index) =>
                            _EmployeeCard(employee: employees[index]),
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _EmployeeCard extends StatelessWidget {
  const _EmployeeCard({required this.employee});

  final AppUser employee;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final statusColor = employee.isActive ? scheme.primary : scheme.error;
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(AppRadius.lg),
        onTap: () =>
            context.go(AppRoutes.permissionManagement, extra: employee),
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.md),
          child: Row(
            children: [
              CircleAvatar(
                radius: 24,
                backgroundColor: scheme.surfaceContainer,
                child: Text(
                  employee.initials,
                  style: AppTypography.titleMedium.copyWith(
                    color: employee.isActive
                        ? scheme.primary
                        : scheme.onSurfaceVariant,
                  ),
                ),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(employee.fullName, style: AppTypography.titleMedium),
                    Text(
                      employee.username ?? employee.phone ?? 'Employee',
                      style: AppTypography.monoSmall.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.xs),
                    Row(
                      children: [
                        Container(
                          width: 8,
                          height: 8,
                          decoration: BoxDecoration(
                            color: statusColor,
                            shape: BoxShape.circle,
                          ),
                        ),
                        const SizedBox(width: AppSpacing.xs),
                        Text(
                          employee.isActive ? 'Active' : 'Inactive',
                          style: AppTypography.labelSmall.copyWith(
                            color: employee.isActive
                                ? scheme.primary
                                : scheme.error,
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              Icon(Symbols.chevron_right, color: scheme.onSurfaceVariant),
            ],
          ),
        ),
      ),
    );
  }
}
