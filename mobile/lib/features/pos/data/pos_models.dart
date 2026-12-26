import 'package:flutter/foundation.dart';

class PosCategory {
  const PosCategory({
    required this.id,
    required this.name,
    required this.isActive,
  });

  final String id;
  final String name;
  final bool isActive;

  factory PosCategory.fromJson(Map<String, dynamic> json) => PosCategory(
    id: json['id'].toString(),
    name: json['name'].toString(),
    isActive: json['is_active'] as bool? ?? true,
  );
}

@immutable
class PosProduct {
  const PosProduct({
    required this.id,
    required this.name,
    required this.categoryId,
    required this.categoryName,
    required this.baseUnitId,
    required this.baseUnitSymbol,
    required this.baseSellingPrice,
    required this.isActive,
    this.imageUrl,
  });

  final String id;
  final String name;
  final String categoryId;
  final String categoryName;
  final String baseUnitId;
  final String baseUnitSymbol;
  final double baseSellingPrice;
  final bool isActive;
  final String? imageUrl;

  factory PosProduct.fromJson(Map<String, dynamic> json) {
    final category = json['category'] is Map
        ? Map<String, dynamic>.from(json['category'] as Map)
        : const <String, dynamic>{};
    final baseUnit = json['base_unit'] is Map
        ? Map<String, dynamic>.from(json['base_unit'] as Map)
        : const <String, dynamic>{};
    final rawImageUrl = json['image_url']?.toString().trim();
    return PosProduct(
      id: json['id'].toString(),
      name: json['name'].toString(),
      categoryId: json['category_id'].toString(),
      categoryName: category['name']?.toString() ?? 'Other',
      baseUnitId: json['base_unit_id'].toString(),
      baseUnitSymbol: baseUnit['symbol']?.toString() ?? '',
      baseSellingPrice: _money(json['base_selling_price']),
      isActive: json['is_active'] as bool? ?? true,
      imageUrl: rawImageUrl == null || rawImageUrl.isEmpty ? null : rawImageUrl,
    );
  }

  Map<String, dynamic> toCacheJson() => {
    'id': id,
    'name': name,
    'category_id': categoryId,
    'category': {'name': categoryName},
    'base_unit_id': baseUnitId,
    'base_unit': {'symbol': baseUnitSymbol},
    'base_selling_price': baseSellingPrice.toStringAsFixed(2),
    'image_url': imageUrl,
    'is_active': isActive,
  };

  static double _money(Object? value) =>
      double.tryParse(value?.toString() ?? '0') ?? 0;
}

@immutable
class BarcodeResolution {
  const BarcodeResolution({
    required this.barcodeId,
    required this.barcodeValue,
    required this.product,
    required this.unitId,
    required this.unitSymbol,
    required this.factorToBase,
  });

  final String barcodeId;
  final String barcodeValue;
  final PosProduct product;
  final String unitId;
  final String unitSymbol;
  final double factorToBase;

  factory BarcodeResolution.fromJson(Map<String, dynamic> json) {
    final unit = json['unit'] is Map
        ? Map<String, dynamic>.from(json['unit'] as Map)
        : const <String, dynamic>{};
    final productJson = Map<String, dynamic>.from(json['product'] as Map);
    final resolvedUnitId =
        unit['id']?.toString() ?? json['unit_id']?.toString() ?? '';
    return BarcodeResolution(
      barcodeId: json['barcode_id'].toString(),
      barcodeValue: json['barcode_value'].toString(),
      product: PosProduct.fromJson(productJson),
      unitId: resolvedUnitId,
      unitSymbol: unit['symbol']?.toString() ?? '',
      factorToBase:
          double.tryParse(json['factor_to_base']?.toString() ?? '1') ?? 1,
    );
  }
}

@immutable
class PosSaleItem {
  const PosSaleItem({
    required this.id,
    required this.productId,
    required this.productName,
    required this.unitId,
    required this.unitSymbol,
    required this.quantity,
    required this.unitPrice,
    required this.lineTotal,
    this.productImageUrl,
  });

  final String id;
  final String productId;
  final String productName;
  final String unitId;
  final String unitSymbol;
  final double quantity;
  final double unitPrice;
  final double lineTotal;
  final String? productImageUrl;

  factory PosSaleItem.fromJson(Map<String, dynamic> json) {
    final rawImageUrl = json['product_image_url']?.toString().trim();
    return PosSaleItem(
      id: json['id'].toString(),
      productId: json['product_id'].toString(),
      productName: json['product_name_snapshot'].toString(),
      unitId: json['unit_id'].toString(),
      unitSymbol: json['unit_symbol_snapshot'].toString(),
      quantity: double.tryParse(json['quantity'].toString()) ?? 0,
      unitPrice: double.tryParse(json['unit_price'].toString()) ?? 0,
      lineTotal: double.tryParse(json['line_total'].toString()) ?? 0,
      productImageUrl: rawImageUrl == null || rawImageUrl.isEmpty
          ? null
          : rawImageUrl,
    );
  }
}

@immutable
class PosPayment {
  const PosPayment({
    required this.id,
    required this.method,
    required this.amount,
    required this.status,
    this.amountTendered,
    this.changeAmount,
  });

  final String id;
  final String method;
  final double amount;
  final String status;
  final double? amountTendered;
  final double? changeAmount;

  factory PosPayment.fromJson(Map<String, dynamic> json) => PosPayment(
    id: json['id'].toString(),
    method: json['method'].toString(),
    amount: double.tryParse(json['amount'].toString()) ?? 0,
    status: json['status'].toString(),
    amountTendered: json['amount_tendered'] == null
        ? null
        : double.tryParse(json['amount_tendered'].toString()),
    changeAmount: json['change_amount'] == null
        ? null
        : double.tryParse(json['change_amount'].toString()),
  );
}

@immutable
class PosSale {
  const PosSale({
    required this.id,
    required this.saleNumber,
    required this.status,
    required this.source,
    required this.subtotal,
    required this.discountTotal,
    required this.grandTotal,
    required this.amountPaid,
    required this.amountDue,
    required this.items,
    required this.payments,
    this.createdAt,
  });

  final String id;
  final String saleNumber;
  final String status;
  final String source;
  final double subtotal;
  final double discountTotal;
  final double grandTotal;
  final double amountPaid;
  final double amountDue;
  final List<PosSaleItem> items;
  final List<PosPayment> payments;
  final DateTime? createdAt;

  int get itemCount =>
      items.fold<int>(0, (total, item) => total + item.quantity.ceil());

  factory PosSale.fromJson(Map<String, dynamic> json) {
    final items = json['items'] is List
        ? (json['items'] as List)
              .map(
                (item) => PosSaleItem.fromJson(
                  Map<String, dynamic>.from(item as Map),
                ),
              )
              .toList()
        : <PosSaleItem>[];
    final payments = json['payments'] is List
        ? (json['payments'] as List)
              .map(
                (item) =>
                    PosPayment.fromJson(Map<String, dynamic>.from(item as Map)),
              )
              .toList()
        : <PosPayment>[];
    return PosSale(
      id: json['id'].toString(),
      saleNumber: json['sale_number'].toString(),
      status: json['status'].toString(),
      source: json['source'].toString(),
      subtotal: double.tryParse(json['subtotal'].toString()) ?? 0,
      discountTotal: double.tryParse(json['discount_total'].toString()) ?? 0,
      grandTotal: double.tryParse(json['grand_total'].toString()) ?? 0,
      amountPaid: double.tryParse(json['amount_paid'].toString()) ?? 0,
      amountDue: double.tryParse(json['amount_due'].toString()) ?? 0,
      items: List.unmodifiable(items),
      payments: List.unmodifiable(payments),
      createdAt: json['created_at'] != null
          ? DateTime.tryParse(json['created_at'].toString())
          : null,
    );
  }
}

@immutable
class PosReceipt {
  const PosReceipt({
    required this.receiptNumber,
    required this.cashierName,
    required this.currency,
    required this.issuedAt,
    required this.items,
    required this.subtotal,
    required this.discountTotal,
    required this.grandTotal,
    required this.payments,
  });

  final String receiptNumber;
  final String? cashierName;
  final String currency;
  final DateTime? issuedAt;
  final List<PosSaleItem> items;
  final double subtotal;
  final double discountTotal;
  final double grandTotal;
  final List<PosPayment> payments;

  factory PosReceipt.fromJson(Map<String, dynamic> json) => PosReceipt(
    receiptNumber:
        json['sale_number']?.toString() ??
        json['receipt_number']?.toString() ??
        '',
    cashierName: json['cashier_name']?.toString(),
    currency: json['currency']?.toString() ?? 'TZS',
    issuedAt: DateTime.tryParse(json['issued_at']?.toString() ?? ''),
    items: json['items'] is List
        ? (json['items'] as List)
              .map(
                (item) => PosSaleItem.fromJson(
                  Map<String, dynamic>.from(item as Map),
                ),
              )
              .toList(growable: false)
        : const <PosSaleItem>[],
    subtotal: double.tryParse(json['subtotal'].toString()) ?? 0,
    discountTotal: double.tryParse(json['discount_total'].toString()) ?? 0,
    grandTotal: double.tryParse(json['grand_total'].toString()) ?? 0,
    payments: json['payments'] is List
        ? (json['payments'] as List)
              .map(
                (item) =>
                    PosPayment.fromJson(Map<String, dynamic>.from(item as Map)),
              )
              .toList(growable: false)
        : const <PosPayment>[],
  );
}
