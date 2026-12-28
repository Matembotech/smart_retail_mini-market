import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/network/api_endpoints.dart';
import '../../../core/network/connectivity_service.dart'
    show NetworkStatus, connectivityServiceProvider;
import '../../../core/utils/money_formatter.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/feedback_views.dart';
import '../../../core/widgets/product_image_thumbnail.dart';
import '../../../core/widgets/status_chip.dart';
import '../../auth/application/auth_providers.dart';
import '../../auth/application/permission_providers.dart';
import '../../notifications/presentation/notifications_screen.dart';
import '../../owner/presentation/owner_widgets.dart';
import '../../pos/data/pos_models.dart';
import 'employee_navigation.dart';
import 'employee_state_screens.dart';

/// Employee product catalogue screen.
///
/// - Viewing requires `view_products`.
/// - Adding, editing, and deactivating products/prices requires
///   `manage_products_prices`.
class EmployeeProductsScreen extends ConsumerStatefulWidget {
  const EmployeeProductsScreen({super.key});

  @override
  ConsumerState<EmployeeProductsScreen> createState() =>
      _EmployeeProductsScreenState();
}

class _EmployeeProductsScreenState
    extends ConsumerState<EmployeeProductsScreen> {
  AsyncValue<List<PosProduct>> _products = const AsyncValue.loading();
  List<PosCategory> _categories = const [];
  String _query = '';
  String _selectedCategoryId = 'all';

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load({bool refreshPermissions = false}) async {
    if (refreshPermissions) {
      await ref
          .read(permissionControllerProvider.notifier)
          .refresh(force: true);
    }
    if (!mounted) return;
    setState(() => _products = const AsyncValue.loading());
    try {
      final api = ref.read(apiClientProvider);
      final responses = await Future.wait<dynamic>([
        api.get<dynamic>(
          ApiEndpoints.products,
          queryParameters: const <String, dynamic>{'limit': 200},
        ),
        api.get<dynamic>(ApiEndpoints.categories),
      ]);
      final rawProducts = responses[0];
      final rawCategories = responses[1];

      final items = _extractList(rawProducts)
          .map((item) => PosProduct.fromJson(Map<String, dynamic>.from(item)))
          .toList(growable: false);
      final categories = _extractList(rawCategories)
          .map((item) => PosCategory.fromJson(Map<String, dynamic>.from(item)))
          .toList(growable: false);

      if (!mounted) return;
      setState(() {
        _products = AsyncValue.data(items);
        _categories = categories;
      });
    } catch (error, stack) {
      if (mounted) {
        setState(() => _products = AsyncValue.error(error, stack));
      }
    }
  }

  static List<Map<dynamic, dynamic>> _extractList(Object? raw) {
    if (raw is List) {
      return raw.whereType<Map<dynamic, dynamic>>().toList(growable: false);
    }
    if (raw is Map && raw['items'] is List) {
      return (raw['items'] as List).whereType<Map<dynamic, dynamic>>().toList(
        growable: false,
      );
    }
    return const [];
  }

  Future<void> _showEditProduct(PosProduct product) async {
    final saved = await showOwnerSheet<bool>(
      context,
      title: 'Edit product',
      builder: (_) => _EditProductSheet(product: product),
    );
    if (saved == true && mounted) {
      showOwnerSnackBar(context, 'Product updated.');
      await _load();
    }
  }

  Future<void> _showAddProduct() async {
    final saved = await showOwnerSheet<bool>(
      context,
      title: 'Add product',
      builder: (_) => _AddProductSheet(categories: _categories),
    );
    if (saved == true && mounted) {
      showOwnerSnackBar(context, 'Product created.');
      await _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final permissions = ref.watch(permissionControllerProvider);
    final canManage = permissions.canManageProducts;
    final source = _products.value ?? const <PosProduct>[];
    final query = _query.trim().toLowerCase();
    final filtered = source
        .where((product) {
          final matchesCategory =
              _selectedCategoryId == 'all' ||
              product.categoryId == _selectedCategoryId;
          final matchesQuery =
              query.isEmpty ||
              product.name.toLowerCase().contains(query) ||
              product.categoryName.toLowerCase().contains(query);
          return matchesCategory && matchesQuery;
        })
        .toList(growable: false);

    return Scaffold(
      backgroundColor: scheme.surface,
      appBar: AppBar(
        title: const Text('Products'),
        actions: [
          if (canManage)
            IconButton(
              tooltip: 'Add product',
              onPressed: _showAddProduct,
              icon: const Icon(Symbols.add),
            ),
          const NotificationBellButton(),
          IconButton(
            tooltip: 'Refresh',
            onPressed: () => _load(refreshPermissions: true),
            icon: const Icon(Symbols.refresh),
          ),
        ],
      ),
      body: Column(
        children: [
          const EmployeePermissionSyncBanner(),
          Expanded(
            child: Center(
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
                      child: Column(
                        children: [
                          TextField(
                            onChanged: (value) =>
                                setState(() => _query = value),
                            decoration: const InputDecoration(
                              hintText: 'Search products...',
                              prefixIcon: Icon(Symbols.search),
                            ),
                          ),
                          if (_categories.isNotEmpty) ...[
                            const SizedBox(height: AppSpacing.sm),
                            SizedBox(
                              height: 36,
                              child: ListView(
                                scrollDirection: Axis.horizontal,
                                children: [
                                  _buildCategoryChip(scheme, 'all', 'All'),
                                  for (final category in _categories)
                                    _buildCategoryChip(
                                      scheme,
                                      category.id,
                                      category.name,
                                    ),
                                ],
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                    Expanded(
                      child: _products.when(
                        loading: () => const AppLoadingView(),
                        error: (error, _) => AppErrorView(
                          message: error.toString(),
                          onRetry: () => _load(refreshPermissions: true),
                        ),
                        data: (_) {
                          if (filtered.isEmpty) {
                            return const AppEmptyView(
                              icon: Symbols.inventory_2,
                              title: 'No products found',
                              message: 'Try a different search term or category filter.',
                            );
                          }
                          return RefreshIndicator(
                            onRefresh: () => _load(refreshPermissions: true),
                            child: ListView.separated(
                              padding: const EdgeInsets.fromLTRB(
                                AppSpacing.pageMargin,
                                0,
                                AppSpacing.pageMargin,
                                AppSpacing.xl,
                              ),
                              itemCount: filtered.length,
                              separatorBuilder: (_, _) =>
                                  const SizedBox(height: AppSpacing.sm),
                              itemBuilder: (context, index) {
                                final product = filtered[index];
                                return _EmployeeProductCard(
                                  product: product,
                                  canManage: canManage,
                                  onEdit: () => _showEditProduct(product),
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
      bottomNavigationBar: const EmployeeBottomNavigation(
        currentRoute: AppRoutes.employeeProducts,
      ),
    );
  }

  Widget _buildCategoryChip(ColorScheme scheme, String id, String label) {
    final selected = _selectedCategoryId == id;
    return Padding(
      padding: const EdgeInsets.only(right: AppSpacing.xs),
      child: ChoiceChip(
        label: Text(label),
        selected: selected,
        onSelected: (_) => setState(() => _selectedCategoryId = id),
        selectedColor: scheme.primary,
        labelStyle: TextStyle(
          color: selected ? scheme.onPrimary : scheme.onSurfaceVariant,
        ),
      ),
    );
  }
}

class _EmployeeProductCard extends StatelessWidget {
  const _EmployeeProductCard({
    required this.product,
    required this.canManage,
    required this.onEdit,
  });

  final PosProduct product;
  final bool canManage;
  final VoidCallback onEdit;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.md),
        child: Row(
          children: [
            ProductImageThumbnail(imageUrl: product.imageUrl, size: 52),
            const SizedBox(width: AppSpacing.md),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    product.name,
                    style: AppTypography.titleMedium.copyWith(
                      color: scheme.onSurface,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Row(
                    children: [
                      Flexible(
                        child: Text(
                          product.categoryName,
                          overflow: TextOverflow.ellipsis,
                          style: AppTypography.labelSmall.copyWith(
                            color: scheme.onSurfaceVariant,
                          ),
                        ),
                      ),
                      const SizedBox(width: AppSpacing.sm),
                      StatusChip(
                        label: product.isActive ? 'Active' : 'Inactive',
                        tone: product.isActive
                            ? AppStatusTone.success
                            : AppStatusTone.neutral,
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(width: AppSpacing.sm),
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(
                  MoneyFormatter.format(product.baseSellingPrice),
                  style: AppTypography.monoMedium.copyWith(
                    color: scheme.onSurface,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                if (canManage)
                  IconButton(
                    tooltip: 'Edit product',
                    onPressed: onEdit,
                    icon: const Icon(Symbols.edit, size: 18),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _EditProductSheet extends ConsumerStatefulWidget {
  const _EditProductSheet({required this.product});

  final PosProduct product;

  @override
  ConsumerState<_EditProductSheet> createState() => _EditProductSheetState();
}

class _EditProductSheetState extends ConsumerState<_EditProductSheet> {
  late final TextEditingController _nameController;
  late final TextEditingController _priceController;
  final TextEditingController _passwordController = TextEditingController();
  late bool _isActive;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController(text: widget.product.name);
    _priceController = TextEditingController(
      text: widget.product.baseSellingPrice.toStringAsFixed(2),
    );
    _isActive = widget.product.isActive;
  }

  @override
  void dispose() {
    _nameController.dispose();
    _priceController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final name = _nameController.text.trim();
    final priceText = normalizeDecimalInput(_priceController.text);
    final newPrice = double.tryParse(priceText);
    if (name.isEmpty) {
      setState(() => _error = 'Product name is required.');
      return;
    }
    if (newPrice == null || newPrice < 0) {
      setState(() => _error = 'Enter a valid selling price.');
      return;
    }
    final priceChanged =
        (newPrice - widget.product.baseSellingPrice).abs() > 0.001;
    if (priceChanged && _passwordController.text.isEmpty) {
      setState(
        () => _error = 'Enter your password to authorize the price change.',
      );
      return;
    }

    // Price changes require a live network connection.
    if (priceChanged) {
      final connectivity = ref.read(connectivityServiceProvider);
      final status = await connectivity.check();
      if (status == NetworkStatus.offline) {
        setState(
          () => _error = 'Price changes require a network connection. Please reconnect and try again.',
        );
        return;
      }
    }

    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      Map<String, String>? headers;
      if (priceChanged) {
        final reauthToken = await ref
            .read(authControllerProvider.notifier)
            .reauthenticate(_passwordController.text);
        headers = <String, String>{'X-Reauth-Token': reauthToken};
      }

      await ref
          .read(apiClientProvider)
          .patch<Map<String, dynamic>>(
            '${ApiEndpoints.products}/${widget.product.id}',
            headers: headers,
            data: <String, dynamic>{
              'name': name,
              'base_selling_price': newPrice.toStringAsFixed(2),
              'is_active': _isActive,
              'reason': 'Updated from mobile catalogue',
            },
          );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      if (mounted) {
        setState(() {
          _saving = false;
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
        AppTextField(controller: _nameController, label: 'Product name'),
        const SizedBox(height: AppSpacing.md),
        AppTextField(
          controller: _priceController,
          label: 'Selling price (TZS)',
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
        ),
        const SizedBox(height: AppSpacing.sm),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Active'),
          value: _isActive,
          onChanged: (value) => setState(() => _isActive = value),
        ),
        const SizedBox(height: AppSpacing.sm),
        AppTextField(
          controller: _passwordController,
          label: 'Your password (required for price changes)',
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
          label: _saving ? 'Saving...' : 'Save changes',
          onPressed: _saving ? null : _save,
        ),
      ],
    );
  }
}

class _AddProductSheet extends ConsumerStatefulWidget {
  const _AddProductSheet({required this.categories});

  final List<PosCategory> categories;

  @override
  ConsumerState<_AddProductSheet> createState() => _AddProductSheetState();
}

class _AddProductSheetState extends ConsumerState<_AddProductSheet> {
  final TextEditingController _nameController = TextEditingController();
  final TextEditingController _priceController = TextEditingController();
  String? _categoryId;
  String? _unitId;
  List<Map<String, dynamic>> _units = const [];
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    if (widget.categories.isNotEmpty) {
      _categoryId = widget.categories.first.id;
    }
    Future.microtask(_loadUnits);
  }

  @override
  void dispose() {
    _nameController.dispose();
    _priceController.dispose();
    super.dispose();
  }

  Future<void> _loadUnits() async {
    try {
      final raw = await ref
          .read(apiClientProvider)
          .get<dynamic>(ApiEndpoints.units);
      final units = raw is List
          ? raw
                .whereType<Map<dynamic, dynamic>>()
                .map((e) => Map<String, dynamic>.from(e))
                .toList(growable: false)
          : const <Map<String, dynamic>>[];
      if (mounted) {
        setState(() {
          _units = units;
          if (_unitId == null && units.isNotEmpty) {
            _unitId = units.first['id']?.toString();
          }
        });
      }
    } catch (_) {
      // Errors surface when submitting if unit is missing.
    }
  }

  Future<void> _submit() async {
    final name = _nameController.text.trim();
    final price = double.tryParse(normalizeDecimalInput(_priceController.text));
    if (name.isEmpty || price == null || price < 0) {
      setState(() => _error = 'Enter a valid product name and selling price.');
      return;
    }
    if (_categoryId == null || _unitId == null) {
      setState(() => _error = 'Select a category and base unit.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await ref
          .read(apiClientProvider)
          .post<Map<String, dynamic>>(
            ApiEndpoints.products,
            data: <String, dynamic>{
              'name': name,
              'category_id': _categoryId,
              'base_unit_id': _unitId,
              'base_selling_price': price.toStringAsFixed(2),
            },
          );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      if (mounted) {
        setState(() {
          _saving = false;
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
        AppTextField(controller: _nameController, label: 'Product name'),
        const SizedBox(height: AppSpacing.md),
        AppTextField(
          controller: _priceController,
          label: 'Selling price (TZS)',
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
        ),
        const SizedBox(height: AppSpacing.md),
        DropdownButtonFormField<String>(
          initialValue: _categoryId,
          decoration: const InputDecoration(labelText: 'Category'),
          items: widget.categories
              .map((c) => DropdownMenuItem(value: c.id, child: Text(c.name)))
              .toList(growable: false),
          onChanged: (value) => setState(() => _categoryId = value),
        ),
        const SizedBox(height: AppSpacing.md),
        DropdownButtonFormField<String>(
          initialValue: _unitId,
          decoration: const InputDecoration(labelText: 'Base unit'),
          items: _units
              .map(
                (u) => DropdownMenuItem(
                  value: u['id']?.toString(),
                  child: Text(u['name']?.toString() ?? 'Unit'),
                ),
              )
              .toList(growable: false),
          onChanged: (value) => setState(() => _unitId = value),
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
          label: _saving ? 'Creating...' : 'Create product',
          onPressed: _saving ? null : _submit,
        ),
      ],
    );
  }
}
