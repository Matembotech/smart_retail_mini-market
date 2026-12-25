import 'package:flutter/foundation.dart';

String _text(Object? value) => value?.toString() ?? '';

String? _optionalText(Object? value) {
  if (value == null) return null;
  final text = value.toString();
  return text.isEmpty ? null : text;
}

double _number(Object? value) {
  if (value == null) return 0;
  if (value is num) return value.toDouble();
  return double.tryParse(value.toString().trim()) ?? 0;
}

int _integer(Object? value) {
  if (value is int) return value;
  if (value is num) return value.toInt();
  return int.tryParse(value?.toString() ?? '') ?? 0;
}

bool _boolean(Object? value) {
  if (value is bool) return value;
  final text = value?.toString().toLowerCase();
  return text == 'true' || text == '1';
}

String _titleCase(String value) {
  if (value.isEmpty) return value;
  final cleaned = value.replaceAll('_', ' ');
  return '${cleaned[0].toUpperCase()}${cleaned.substring(1)}';
}

/// Product reference used when composing a purchase order.
@immutable
class ProductOption {
  const ProductOption({
    required this.id,
    required this.name,
    required this.unitSymbol,
    required this.costPrice,
    required this.isActive,
  });

  final String id;
  final String name;
  final String unitSymbol;
  final String costPrice;
  final bool isActive;

  factory ProductOption.fromJson(Map<String, dynamic> json) {
    final baseUnit = json['base_unit'];
    return ProductOption(
      id: _text(json['id']),
      name: _text(json['name']),
      unitSymbol: baseUnit is Map ? _text(baseUnit['symbol']) : 'unit',
      costPrice: _text(json['cost_price']),
      isActive: _boolean(json['is_active']),
    );
  }
}

@immutable
class Supplier {
  const Supplier({
    required this.id,
    required this.name,
    required this.contactName,
    required this.phone,
    required this.email,
    required this.address,
    required this.isActive,
  });

  final String id;
  final String name;
  final String? contactName;
  final String? phone;
  final String? email;
  final String? address;
  final bool isActive;

  factory Supplier.fromJson(Map<String, dynamic> json) => Supplier(
    id: _text(json['id']),
    name: _text(json['name']),
    contactName: _optionalText(json['contact_name']),
    phone: _optionalText(json['phone']),
    email: _optionalText(json['email']),
    address: _optionalText(json['address']),
    isActive: _boolean(json['is_active']),
  );
}

@immutable
class PurchaseItem {
  const PurchaseItem({
    required this.id,
    required this.productName,
    required this.unitSymbol,
    required this.quantity,
    required this.unitCost,
    required this.receivedQuantity,
    required this.remainingQuantity,
    required this.lineTotal,
  });

  final String id;
  final String productName;
  final String unitSymbol;
  final String quantity;
  final String unitCost;
  final String receivedQuantity;
  final String remainingQuantity;
  final String lineTotal;

  double get remainingValue => _number(remainingQuantity);

  factory PurchaseItem.fromJson(Map<String, dynamic> json) => PurchaseItem(
    id: _text(json['id']),
    productName: _text(json['product_name']),
    unitSymbol: _text(json['unit_symbol']),
    quantity: _text(json['quantity']),
    unitCost: _text(json['unit_cost']),
    receivedQuantity: _text(json['received_quantity']),
    remainingQuantity: _text(json['remaining_quantity']),
    lineTotal: _text(json['line_total']),
  );
}

@immutable
class PurchaseReceiptItem {
  const PurchaseReceiptItem({
    required this.id,
    required this.purchaseItemId,
    required this.quantity,
    required this.baseQuantity,
    required this.unitCost,
  });

  final String id;
  final String purchaseItemId;
  final String quantity;
  final String baseQuantity;
  final String unitCost;

  factory PurchaseReceiptItem.fromJson(Map<String, dynamic> json) =>
      PurchaseReceiptItem(
        id: _text(json['id']),
        purchaseItemId: _text(json['purchase_item_id']),
        quantity: _text(json['quantity']),
        baseQuantity: _text(json['base_quantity']),
        unitCost: _text(json['unit_cost']),
      );
}

@immutable
class PurchaseReceipt {
  const PurchaseReceipt({
    required this.id,
    required this.note,
    required this.createdAt,
    required this.items,
  });

  final String id;
  final String? note;
  final String createdAt;
  final List<PurchaseReceiptItem> items;

  factory PurchaseReceipt.fromJson(Map<String, dynamic> json) {
    final rawItems = json['items'];
    return PurchaseReceipt(
      id: _text(json['id']),
      note: _optionalText(json['note']),
      createdAt: _text(json['created_at']),
      items: rawItems is List
          ? rawItems
                .whereType<Map>()
                .map(
                  (item) => PurchaseReceiptItem.fromJson(
                    Map<String, dynamic>.from(item),
                  ),
                )
                .toList(growable: false)
          : const <PurchaseReceiptItem>[],
    );
  }
}

@immutable
class Purchase {
  const Purchase({
    required this.id,
    required this.purchaseNumber,
    required this.supplierId,
    required this.supplierName,
    required this.status,
    required this.notes,
    required this.totalCost,
    required this.createdAt,
    required this.items,
    required this.receipts,
  });

  final String id;
  final String purchaseNumber;
  final String supplierId;
  final String supplierName;
  final String status;
  final String? notes;
  final String totalCost;
  final String createdAt;
  final List<PurchaseItem> items;
  final List<PurchaseReceipt> receipts;

  String get statusLabel => _titleCase(status);
  bool get isDraft => status == 'draft';
  bool get isCancelled => status == 'cancelled';
  bool get isFullyReceived => status == 'received';
  bool get canReceive =>
      !isCancelled && items.any((item) => item.remainingValue > 0);

  factory Purchase.fromJson(Map<String, dynamic> json) {
    final rawItems = json['items'];
    final rawReceipts = json['receipts'];
    return Purchase(
      id: _text(json['id']),
      purchaseNumber: _text(json['purchase_number']),
      supplierId: _text(json['supplier_id']),
      supplierName: _text(json['supplier_name']),
      status: _text(json['status']),
      notes: _optionalText(json['notes']),
      totalCost: _text(json['total_cost']),
      createdAt: _text(json['created_at']),
      items: rawItems is List
          ? rawItems
                .whereType<Map>()
                .map(
                  (item) =>
                      PurchaseItem.fromJson(Map<String, dynamic>.from(item)),
                )
                .toList(growable: false)
          : const <PurchaseItem>[],
      receipts: rawReceipts is List
          ? rawReceipts
                .whereType<Map>()
                .map(
                  (item) =>
                      PurchaseReceipt.fromJson(Map<String, dynamic>.from(item)),
                )
                .toList(growable: false)
          : const <PurchaseReceipt>[],
    );
  }
}

@immutable
class InventoryBalance {
  const InventoryBalance({
    required this.productId,
    required this.productName,
    required this.baseUnitSymbol,
    required this.onHandBaseQty,
    required this.reorderLevel,
    required this.isLowStock,
    required this.updatedAt,
  });

  final String productId;
  final String productName;
  final String baseUnitSymbol;
  final String onHandBaseQty;
  final String reorderLevel;
  final bool isLowStock;
  final String? updatedAt;

  factory InventoryBalance.fromJson(Map<String, dynamic> json) {
    final product = json['product'] is Map
        ? Map<String, dynamic>.from(json['product'] as Map)
        : const <String, dynamic>{};
    final baseUnit = product['base_unit'] is Map
        ? Map<String, dynamic>.from(product['base_unit'] as Map)
        : const <String, dynamic>{};
    final productId = _text(json['product_id'] ?? product['id']);
    final productName = _text(product['name']);
    return InventoryBalance(
      productId: productId,
      productName: productName.isEmpty ? productId : productName,
      baseUnitSymbol: _text(baseUnit['symbol']),
      onHandBaseQty: _text(json['on_hand_base_qty']),
      reorderLevel: _text(json['reorder_level']),
      isLowStock: _boolean(json['is_low_stock']),
      updatedAt: _optionalText(json['updated_at']),
    );
  }
}

@immutable
class StockMovement {
  const StockMovement({
    required this.id,
    required this.productId,
    required this.movementType,
    required this.baseQuantityDelta,
    required this.balanceAfter,
    required this.sourceType,
    required this.reason,
    required this.createdAt,
  });

  final String id;
  final String productId;
  final String movementType;
  final String baseQuantityDelta;
  final String balanceAfter;
  final String sourceType;
  final String? reason;
  final String createdAt;

  String get typeLabel => _titleCase(movementType);

  factory StockMovement.fromJson(Map<String, dynamic> json) => StockMovement(
    id: _text(json['id']),
    productId: _text(json['product_id']),
    movementType: _text(json['movement_type']),
    baseQuantityDelta: _text(json['base_quantity_delta']),
    balanceAfter: _text(json['balance_after']),
    sourceType: _text(json['source_type']),
    reason: _optionalText(json['reason']),
    createdAt: _text(json['created_at']),
  );
}

@immutable
class ExpenseCategory {
  const ExpenseCategory({
    required this.id,
    required this.name,
    required this.description,
    required this.isActive,
  });

  final String id;
  final String name;
  final String? description;
  final bool isActive;

  factory ExpenseCategory.fromJson(Map<String, dynamic> json) =>
      ExpenseCategory(
        id: _text(json['id']),
        name: _text(json['name']),
        description: _optionalText(json['description']),
        isActive: _boolean(json['is_active']),
      );
}

@immutable
class Expense {
  const Expense({
    required this.id,
    required this.categoryId,
    required this.categoryName,
    required this.amount,
    required this.description,
    required this.spentAt,
    required this.recordedByName,
  });

  final String id;
  final String categoryId;
  final String categoryName;
  final String amount;
  final String description;
  final String spentAt;
  final String? recordedByName;

  factory Expense.fromJson(Map<String, dynamic> json) {
    final categoryName = _text(json['category_name']);
    return Expense(
      id: _text(json['id']),
      categoryId: _text(json['category_id']),
      categoryName: categoryName.isEmpty ? 'Uncategorised' : categoryName,
      amount: _text(json['amount']),
      description: _text(json['description']),
      spentAt: _text(json['spent_at']),
      recordedByName: _optionalText(json['recorded_by_name']),
    );
  }
}

@immutable
class ExpenseSummary {
  const ExpenseSummary({required this.totalAmount, required this.expenseCount});

  final String totalAmount;
  final int expenseCount;

  factory ExpenseSummary.fromJson(Map<String, dynamic> json) => ExpenseSummary(
    totalAmount: _text(json['total_amount']),
    expenseCount: _integer(json['expense_count']),
  );
}

@immutable
class MonthlyReport {
  const MonthlyReport({
    required this.id,
    required this.periodYear,
    required this.periodMonth,
    required this.periodLabel,
    required this.status,
    required this.deliveryStatus,
    required this.sendEmail,
    required this.generatedAt,
    required this.lastError,
    required this.lastDeliveryError,
  });

  final String id;
  final int periodYear;
  final int periodMonth;
  final String periodLabel;
  final String status;
  final String deliveryStatus;
  final bool sendEmail;
  final String? generatedAt;
  final String? lastError;
  final String? lastDeliveryError;

  String get statusLabel => _titleCase(status);
  String get deliveryLabel => _titleCase(deliveryStatus);
  bool get isCompleted => status == 'completed';
  bool get isFailed => status == 'failed';
  bool get isPending => status == 'pending' || status == 'generating';

  factory MonthlyReport.fromJson(Map<String, dynamic> json) => MonthlyReport(
    id: _text(json['id']),
    periodYear: _integer(json['period_year']),
    periodMonth: _integer(json['period_month']),
    periodLabel: _text(json['period_label']),
    status: _text(json['status']),
    deliveryStatus: _text(json['delivery_status']),
    sendEmail: _boolean(json['send_email']),
    generatedAt: _optionalText(json['generated_at']),
    lastError: _optionalText(json['last_error']),
    lastDeliveryError: _optionalText(json['last_delivery_error']),
  );
}

@immutable
class MonthlyReportDetail {
  const MonthlyReportDetail({required this.report, required this.content});

  final MonthlyReport report;
  final Map<String, dynamic>? content;

  factory MonthlyReportDetail.fromJson(Map<String, dynamic> json) {
    final rawContent = json['content'];
    return MonthlyReportDetail(
      report: MonthlyReport.fromJson(json),
      content: rawContent is Map ? Map<String, dynamic>.from(rawContent) : null,
    );
  }
}
