import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/feedback_views.dart';
import '../../../core/widgets/status_chip.dart';
import '../data/owner_models.dart';
import '../data/owner_repository.dart';
import 'owner_navigation.dart';
import 'owner_widgets.dart';

class SuppliersScreen extends ConsumerStatefulWidget {
  const SuppliersScreen({super.key});

  @override
  ConsumerState<SuppliersScreen> createState() => _SuppliersScreenState();
}

class _SuppliersScreenState extends ConsumerState<SuppliersScreen> {
  AsyncValue<List<Supplier>> _suppliers = const AsyncValue.loading();

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    setState(() => _suppliers = const AsyncValue.loading());
    try {
      final suppliers = await ref
          .read(ownerRepositoryProvider)
          .suppliers(includeInactive: true);
      if (mounted) setState(() => _suppliers = AsyncValue.data(suppliers));
    } catch (error, stack) {
      if (mounted) setState(() => _suppliers = AsyncValue.error(error, stack));
    }
  }

  Future<void> _openForm({Supplier? supplier}) async {
    final saved = await showOwnerSheet<bool>(
      context,
      title: supplier == null ? 'Add supplier' : 'Edit supplier',
      builder: (sheetContext) => _SupplierFormSheet(supplier: supplier),
    );
    if (saved == true && mounted) {
      showOwnerSnackBar(
        context,
        supplier == null ? 'Supplier added.' : 'Supplier updated.',
      );
      await _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final suppliers = _suppliers.value ?? const <Supplier>[];
    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: OwnerPageHeader(
        title: 'Suppliers',
        subtitle: _suppliers.hasValue
            ? '${suppliers.length} registered'
            : 'Owner tools',
        backRoute: AppRoutes.ownerMore,
      ),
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
                child: AppButton(
                  label: 'Add supplier',
                  icon: Symbols.add,
                  onPressed: () => _openForm(),
                ),
              ),
              Expanded(
                child: _suppliers.when(
                  loading: () => const AppLoadingView(),
                  error: (error, _) =>
                      AppErrorView(message: error.toString(), onRetry: _load),
                  data: (items) {
                    if (items.isEmpty) {
                      return const AppEmptyView(
                        icon: Symbols.local_shipping,
                        title: 'No suppliers yet',
                        message: 'Add a supplier with the button above, then create a purchase order for them.',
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
                          final supplier = items[index];
                          return _SupplierCard(
                            supplier: supplier,
                            onEdit: () => _openForm(supplier: supplier),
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
}

class _SupplierCard extends StatelessWidget {
  const _SupplierCard({required this.supplier, required this.onEdit});

  final Supplier supplier;
  final VoidCallback onEdit;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final details = <String>[
      if (supplier.contactName != null) supplier.contactName!,
      if (supplier.address != null) supplier.address!,
    ];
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
                    supplier.name,
                    style: AppTypography.titleMedium.copyWith(
                      color: scheme.onSurface,
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                StatusChip(
                  label: supplier.isActive ? 'Active' : 'Inactive',
                  tone: supplier.isActive
                      ? AppStatusTone.success
                      : AppStatusTone.neutral,
                ),
              ],
            ),
            if (details.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.xs),
              Text(
                details.join(' · '),
                style: AppTypography.bodyMedium.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
            ],
            if (supplier.phone != null) ...[
              const SizedBox(height: AppSpacing.xs),
              Row(
                children: [
                  Icon(Symbols.call, size: 16, color: scheme.onSurfaceVariant),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(
                    child: Text(
                      supplier.phone!,
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.onSurface,
                      ),
                    ),
                  ),
                ],
              ),
            ],
            if (supplier.email != null) ...[
              const SizedBox(height: AppSpacing.xs),
              Row(
                children: [
                  Icon(Symbols.mail, size: 16, color: scheme.onSurfaceVariant),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(
                    child: Text(
                      supplier.email!,
                      style: AppTypography.bodyMedium.copyWith(
                        color: scheme.onSurface,
                      ),
                    ),
                  ),
                ],
              ),
            ],
            const SizedBox(height: AppSpacing.sm),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: TextButton.icon(
                onPressed: onEdit,
                icon: const Icon(Symbols.edit, size: 18),
                label: const Text('Edit supplier'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SupplierFormSheet extends ConsumerStatefulWidget {
  const _SupplierFormSheet({this.supplier});

  final Supplier? supplier;

  @override
  ConsumerState<_SupplierFormSheet> createState() => _SupplierFormSheetState();
}

class _SupplierFormSheetState extends ConsumerState<_SupplierFormSheet> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _nameController;
  late final TextEditingController _contactController;
  late final TextEditingController _phoneController;
  late final TextEditingController _emailController;
  late final TextEditingController _addressController;
  late bool _active;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final supplier = widget.supplier;
    _nameController = TextEditingController(text: supplier?.name ?? '');
    _contactController = TextEditingController(
      text: supplier?.contactName ?? '',
    );
    _phoneController = TextEditingController(text: supplier?.phone ?? '');
    _emailController = TextEditingController(text: supplier?.email ?? '');
    _addressController = TextEditingController(text: supplier?.address ?? '');
    _active = supplier?.isActive ?? true;
  }

  @override
  void dispose() {
    _nameController.dispose();
    _contactController.dispose();
    _phoneController.dispose();
    _emailController.dispose();
    _addressController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final repository = ref.read(ownerRepositoryProvider);
      final supplier = widget.supplier;
      if (supplier == null) {
        await repository.createSupplier(
          name: _nameController.text,
          contactName: _contactController.text,
          phone: _phoneController.text,
          email: _emailController.text,
          address: _addressController.text,
        );
      } else {
        await repository.updateSupplier(
          supplier.id,
          name: _nameController.text,
          contactName: _contactController.text,
          phone: _phoneController.text,
          email: _emailController.text,
          address: _addressController.text,
          isActive: _active,
        );
      }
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
    return Form(
      key: _formKey,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          OwnerLabeledField(
            label: 'Supplier name *',
            child: AppTextField(
              controller: _nameController,
              hintText: 'e.g. Kilimanjaro Distributors',
              textCapitalization: TextCapitalization.words,
              validator: (value) {
                final text = value?.trim() ?? '';
                if (text.isEmpty) return 'Enter the supplier name.';
                if (text.length < 2) return 'Use at least 2 characters.';
                return null;
              },
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          OwnerLabeledField(
            label: 'Contact person',
            child: AppTextField(
              controller: _contactController,
              hintText: 'Optional',
              textCapitalization: TextCapitalization.words,
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          OwnerLabeledField(
            label: 'Phone',
            child: AppTextField(
              controller: _phoneController,
              hintText: 'Optional',
              keyboardType: TextInputType.phone,
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          OwnerLabeledField(
            label: 'Email',
            child: AppTextField(
              controller: _emailController,
              hintText: 'Optional',
              keyboardType: TextInputType.emailAddress,
              textCapitalization: TextCapitalization.none,
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          OwnerLabeledField(
            label: 'Address',
            child: AppTextField(
              controller: _addressController,
              hintText: 'Optional',
              textCapitalization: TextCapitalization.sentences,
            ),
          ),
          if (widget.supplier != null) ...[
            const SizedBox(height: AppSpacing.sm),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Supplier active'),
              value: _active,
              onChanged: (value) => setState(() => _active = value),
            ),
          ],
          if (_error != null) ...[
            const SizedBox(height: AppSpacing.md),
            OwnerErrorBanner(message: _error!),
          ],
          const SizedBox(height: AppSpacing.lg),
          AppButton(
            label: widget.supplier == null ? 'Add supplier' : 'Save changes',
            isLoading: _saving,
            onPressed: _saving ? null : _submit,
          ),
        ],
      ),
    );
  }
}
