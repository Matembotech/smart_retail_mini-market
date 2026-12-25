import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../../core/network/api_endpoints.dart';
import '../../auth/application/auth_providers.dart';
import '../../auth/domain/auth_models.dart';
import 'owner_models.dart';

class OwnerRepository {
  OwnerRepository(this._apiClient);
  final ApiClient _apiClient;

  Future<Map<String, dynamic>> dashboard() =>
      _apiClient.get<Map<String, dynamic>>(ApiEndpoints.dashboardSummary);

  Future<List<AppUser>> employees() async {
    final data = await _apiClient.get<List<dynamic>>(ApiEndpoints.employees);
    return data
        .map((item) => AppUser.fromJson(Map<String, dynamic>.from(item as Map)))
        .toList(growable: false);
  }

  Future<Map<String, dynamic>> createEmployee({
    required String fullName,
    String? phone,
    String? email,
    required String username,
    required List<String> permissions,
  }) => _apiClient.post<Map<String, dynamic>>(
    ApiEndpoints.employees,
    data: {
      'full_name': fullName,
      'username': username,
      if (phone != null && phone.trim().isNotEmpty) 'phone': phone.trim(),
      if (email != null && email.trim().isNotEmpty) 'email': email.trim(),
      'permissions': permissions,
      'reason': 'Created from mobile owner app',
    },
  );

  Future<AppUser> updateEmployee(
    String userId, {
    bool? isActive,
    String? fullName,
  }) async {
    final data = await _apiClient.patch<Map<String, dynamic>>(
      ApiEndpoints.employee(userId),
      data: {
        'is_active': ?isActive,
        'full_name': ?fullName,
        'reason': 'Updated from mobile owner app',
      },
    );
    return AppUser.fromJson(data);
  }

  Future<AppUser> setPermissions(
    String userId,
    List<String> permissions,
  ) async {
    final data = await _apiClient.put<Map<String, dynamic>>(
      ApiEndpoints.employeePermissions(userId),
      data: {
        'permissions': permissions,
        'reason': 'Permissions updated from mobile owner app',
      },
    );
    return AppUser.fromJson(data);
  }

  Future<Map<String, dynamic>> resetPassword(String userId) =>
      _apiClient.post<Map<String, dynamic>>(
        ApiEndpoints.employeeResetPassword(userId),
        data: {'reason': 'Reset requested from mobile owner app'},
      );

  Future<List<Map<String, dynamic>>> employeeActivity(String userId) async {
    final data = await _apiClient.get<List<dynamic>>(
      ApiEndpoints.employeeActivity(userId),
    );
    return data
        .map((item) => Map<String, dynamic>.from(item as Map))
        .toList(growable: false);
  }

  // -------------------------------------------------------------------------
  // Catalogue products (for purchase ordering)
  // -------------------------------------------------------------------------
  Future<List<ProductOption>> products() async {
    final data = await _apiClient.get<List<dynamic>>(
      ApiEndpoints.products,
      queryParameters: const {'limit': 200, 'is_active': true},
    );
    return data
        .whereType<Map>()
        .map((item) => ProductOption.fromJson(Map<String, dynamic>.from(item)))
        .toList(growable: false);
  }

  // -------------------------------------------------------------------------
  // Suppliers
  // -------------------------------------------------------------------------
  Future<List<Supplier>> suppliers({bool includeInactive = false}) async {
    final data = await _apiClient.get<List<dynamic>>(
      ApiEndpoints.suppliers,
      queryParameters: includeInactive
          ? const {'include_inactive': true}
          : null,
    );
    return data
        .whereType<Map>()
        .map((item) => Supplier.fromJson(Map<String, dynamic>.from(item)))
        .toList(growable: false);
  }

  Future<Supplier> createSupplier({
    required String name,
    String? contactName,
    String? phone,
    String? email,
    String? address,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.suppliers,
      data: {
        'name': name.trim(),
        if (contactName != null && contactName.trim().isNotEmpty)
          'contact_name': contactName.trim(),
        if (phone != null && phone.trim().isNotEmpty) 'phone': phone.trim(),
        if (email != null && email.trim().isNotEmpty) 'email': email.trim(),
        if (address != null && address.trim().isNotEmpty)
          'address': address.trim(),
        'reason': 'Created from mobile owner app',
      },
    );
    return Supplier.fromJson(data);
  }

  Future<Supplier> updateSupplier(
    String supplierId, {
    required String name,
    String? contactName,
    String? phone,
    String? email,
    String? address,
    bool? isActive,
  }) async {
    final data = await _apiClient.patch<Map<String, dynamic>>(
      ApiEndpoints.supplier(supplierId),
      data: {
        'name': name.trim(),
        if (contactName != null && contactName.trim().isNotEmpty)
          'contact_name': contactName.trim(),
        if (phone != null && phone.trim().isNotEmpty) 'phone': phone.trim(),
        if (email != null && email.trim().isNotEmpty) 'email': email.trim(),
        if (address != null && address.trim().isNotEmpty)
          'address': address.trim(),
        'is_active': ?isActive,
        'reason': 'Updated from mobile owner app',
      },
    );
    return Supplier.fromJson(data);
  }

  // -------------------------------------------------------------------------
  // Purchases
  // -------------------------------------------------------------------------
  Future<List<Purchase>> purchases({String? status, int limit = 50}) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.purchases,
      queryParameters: {
        'limit': limit,
        if (status != null && status.isNotEmpty) 'status': status,
      },
    );
    final items = data['items'];
    if (items is! List) return const <Purchase>[];
    return items
        .whereType<Map>()
        .map((item) => Purchase.fromJson(Map<String, dynamic>.from(item)))
        .toList(growable: false);
  }

  Future<Purchase> purchase(String purchaseId) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.purchase(purchaseId),
    );
    return Purchase.fromJson(data);
  }

  Future<Purchase> createPurchase({
    required String supplierId,
    required List<({String productId, String quantity, String unitCost})> items,
    String? notes,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.purchases,
      data: {
        'supplier_id': supplierId,
        'items': [
          for (final item in items)
            {
              'product_id': item.productId,
              'quantity': item.quantity,
              'unit_cost': item.unitCost,
            },
        ],
        if (notes != null && notes.trim().isNotEmpty) 'notes': notes.trim(),
        'reason': 'Created from mobile owner app',
      },
    );
    return Purchase.fromJson(data);
  }

  Future<Purchase> receivePurchase(
    String purchaseId, {
    required List<({String purchaseItemId, String quantityReceived})> items,
    String? note,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.purchaseReceive(purchaseId),
      data: {
        'items': [
          for (final item in items)
            {
              'purchase_item_id': item.purchaseItemId,
              'quantity_received': item.quantityReceived,
            },
        ],
        if (note != null && note.trim().isNotEmpty) 'note': note.trim(),
        'reason': 'Received from mobile owner app',
      },
    );
    return Purchase.fromJson(data);
  }

  Future<Purchase> cancelPurchase(String purchaseId) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.purchaseCancel(purchaseId),
      data: const {'reason': 'Cancelled from mobile owner app'},
    );
    return Purchase.fromJson(data);
  }

  // -------------------------------------------------------------------------
  // Inventory
  // -------------------------------------------------------------------------
  Future<List<InventoryBalance>> inventory({
    String? search,
    bool lowStockOnly = false,
    int limit = 100,
  }) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.inventory,
      queryParameters: {
        'limit': limit,
        if (search != null && search.trim().isNotEmpty) 'search': search.trim(),
        if (lowStockOnly) 'low_stock_only': true,
      },
    );
    final items = data['items'];
    if (items is! List) return const <InventoryBalance>[];
    return items
        .whereType<Map>()
        .map(
          (item) => InventoryBalance.fromJson(Map<String, dynamic>.from(item)),
        )
        .toList(growable: false);
  }

  Future<List<StockMovement>> inventoryMovements({
    String? productId,
    int limit = 50,
  }) async {
    final data = await _apiClient.get<List<dynamic>>(
      ApiEndpoints.inventoryMovements,
      queryParameters: {
        'limit': limit,
        if (productId != null && productId.isNotEmpty) 'product_id': productId,
      },
    );
    return data
        .whereType<Map>()
        .map((item) => StockMovement.fromJson(Map<String, dynamic>.from(item)))
        .toList(growable: false);
  }

  Future<InventoryBalance> adjustStock({
    required String productId,
    String? quantityDelta,
    String? reorderLevel,
    required String reason,
    required String reauthToken,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.inventoryAdjust,
      data: {
        'product_id': productId,
        if (quantityDelta != null && quantityDelta.trim().isNotEmpty)
          'quantity_delta': quantityDelta.trim(),
        if (reorderLevel != null && reorderLevel.trim().isNotEmpty)
          'reorder_level': reorderLevel.trim(),
        'reason': reason.trim(),
      },
      headers: {'X-Reauth-Token': reauthToken},
    );
    final balance = data['balance'];
    if (balance is! Map) {
      throw StateError('Adjustment response is missing the stock balance.');
    }
    return InventoryBalance.fromJson(Map<String, dynamic>.from(balance));
  }

  Future<InventoryBalance> setReorderLevel(
    String productId,
    String reorderLevel, {
    String? reason,
  }) async {
    final data = await _apiClient.patch<Map<String, dynamic>>(
      ApiEndpoints.inventoryReorderLevel(productId),
      data: {'reorder_level': reorderLevel.trim(), 'reason': ?reason},
    );
    return InventoryBalance.fromJson(data);
  }

  // -------------------------------------------------------------------------
  // Expenses
  // -------------------------------------------------------------------------
  Future<List<ExpenseCategory>> expenseCategories({
    bool includeInactive = false,
  }) async {
    final data = await _apiClient.get<List<dynamic>>(
      ApiEndpoints.expenseCategories,
      queryParameters: includeInactive
          ? const {'include_inactive': true}
          : null,
    );
    return data
        .whereType<Map>()
        .map(
          (item) => ExpenseCategory.fromJson(Map<String, dynamic>.from(item)),
        )
        .toList(growable: false);
  }

  Future<ExpenseCategory> createExpenseCategory({
    required String name,
    String? description,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.expenseCategories,
      data: {
        'name': name.trim(),
        if (description != null && description.trim().isNotEmpty)
          'description': description.trim(),
        'reason': 'Created from mobile owner app',
      },
    );
    return ExpenseCategory.fromJson(data);
  }

  Future<List<Expense>> expenses({
    String? categoryId,
    String? search,
    int limit = 50,
  }) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.expenses,
      queryParameters: {
        'limit': limit,
        if (categoryId != null && categoryId.isNotEmpty)
          'category_id': categoryId,
        if (search != null && search.trim().isNotEmpty) 'search': search.trim(),
      },
    );
    final items = data['items'];
    if (items is! List) return const <Expense>[];
    return items
        .whereType<Map>()
        .map((item) => Expense.fromJson(Map<String, dynamic>.from(item)))
        .toList(growable: false);
  }

  Future<ExpenseSummary> expenseSummary() async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.expensesSummary,
    );
    return ExpenseSummary.fromJson(data);
  }

  Future<Expense> createExpense({
    required String categoryId,
    required String amount,
    required String description,
    DateTime? spentAt,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.expenses,
      data: {
        'category_id': categoryId,
        'amount': amount.trim(),
        'description': description.trim(),
        if (spentAt != null) 'spent_at': spentAt.toUtc().toIso8601String(),
      },
    );
    return Expense.fromJson(data);
  }

  // -------------------------------------------------------------------------
  // Monthly reports
  // -------------------------------------------------------------------------
  Future<List<MonthlyReport>> monthlyReports({int limit = 24}) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.monthlyReports,
      queryParameters: {'limit': limit},
    );
    final items = data['items'];
    if (items is! List) return const <MonthlyReport>[];
    return items
        .whereType<Map>()
        .map((item) => MonthlyReport.fromJson(Map<String, dynamic>.from(item)))
        .toList(growable: false);
  }

  Future<MonthlyReportDetail> monthlyReport(String reportId) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.monthlyReport(reportId),
    );
    return MonthlyReportDetail.fromJson(data);
  }

  Future<MonthlyReport> generateMonthlyReport({
    required int year,
    required int month,
    bool sendEmail = true,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.monthlyReportGenerate,
      data: {
        'year': year,
        'month': month,
        'send_email': sendEmail,
        'reason': 'Requested from mobile owner app',
      },
    );
    return MonthlyReport.fromJson(data);
  }

  Future<MonthlyReportDetail> retryMonthlyReport(String reportId) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.monthlyReportRetry(reportId),
      data: const <String, dynamic>{},
    );
    return MonthlyReportDetail.fromJson(data);
  }
}

final ownerRepositoryProvider = Provider<OwnerRepository>(
  (ref) => OwnerRepository(ref.watch(apiClientProvider)),
);
