import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../../../core/network/api_client.dart';
import '../../../core/network/api_endpoints.dart';
import '../../../core/storage/device_id_service.dart';
import '../../../core/storage/offline_queue_repository.dart';
import '../../auth/application/auth_providers.dart';
import 'pos_models.dart';

class PosRepository {
  PosRepository(this._apiClient, this._offlineQueue, this._deviceId);

  final ApiClient _apiClient;
  final OfflineQueueRepository _offlineQueue;
  final DeviceIdService _deviceId;

  Future<List<PosCategory>> listCategories() async {
    final data = await _apiClient.get<List<dynamic>>(ApiEndpoints.categories);
    return data
        .map(
          (item) =>
              PosCategory.fromJson(Map<String, dynamic>.from(item as Map)),
        )
        .toList(growable: false);
  }

  Future<List<PosProduct>> listProducts({
    String? search,
    String? categoryId,
  }) async {
    final data = await _apiClient.get<List<dynamic>>(
      ApiEndpoints.products,
      queryParameters: {
        if (search != null && search.trim().isNotEmpty) 'search': search.trim(),
        'category_id': ?categoryId,
        'is_active': true,
        'limit': 200,
      },
    );
    final products = data
        .map(
          (item) => PosProduct.fromJson(Map<String, dynamic>.from(item as Map)),
        )
        .toList(growable: false);
    await _offlineQueue.upsertCachedProducts(
      products.map(
        (product) => (
          id: product.id,
          name: product.name,
          barcode: null,
          payload: product.toCacheJson(),
        ),
      ),
    );
    return products;
  }

  Future<List<PosProduct>> cachedProducts() async {
    final rows = await _offlineQueue.cachedProducts();
    return rows
        .map(
          (row) => PosProduct.fromJson(
            Map<String, dynamic>.from(jsonDecode(row.payloadJson) as Map),
          ),
        )
        .toList(growable: false);
  }

  Future<BarcodeResolution> resolveBarcode(String barcode) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      '/barcodes/$barcode/resolve',
    );
    return BarcodeResolution.fromJson(data);
  }

  Future<PosSale> createDraft({String? note}) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.salesDrafts,
      data: {'note': note},
    );
    return PosSale.fromJson(data);
  }

  Future<PosSale> addItem({
    required String saleId,
    String? productId,
    String? barcode,
    String? unitId,
    double quantity = 1,
  }) {
    return addItems(
      saleId: saleId,
      add: [
        {
          'product_id': ?productId,
          'barcode_value': ?barcode,
          'unit_id': ?unitId,
          'quantity': quantity.toStringAsFixed(4),
        },
      ],
    );
  }

  /// Adds several lines to a draft sale in one PATCH request.
  Future<PosSale> addItems({
    required String saleId,
    required List<Map<String, Object?>> add,
  }) async {
    if (add.isEmpty) return getSale(saleId);
    final data = await _apiClient.patch<Map<String, dynamic>>(
      ApiEndpoints.saleItems(saleId),
      data: {'add': add},
    );
    return PosSale.fromJson(data);
  }

  /// Resolves and adds a batch of scanned barcodes in one server round trip.
  Future<PosSale> addBarcodeItems({
    required String saleId,
    required Map<String, int> quantities,
  }) {
    return addItems(
      saleId: saleId,
      add: [
        for (final entry in quantities.entries)
          {
            'barcode_value': entry.key,
            'quantity': entry.value.toStringAsFixed(4),
          },
      ],
    );
  }

  Future<PosSale> updateItem({
    required String saleId,
    required String itemId,
    required double quantity,
  }) async {
    final data = await _apiClient.patch<Map<String, dynamic>>(
      ApiEndpoints.saleItems(saleId),
      data: {
        'update': [
          {'item_id': itemId, 'quantity': quantity.toStringAsFixed(4)},
        ],
      },
    );
    return PosSale.fromJson(data);
  }

  Future<PosSale> removeItem({
    required String saleId,
    required String itemId,
  }) async {
    final data = await _apiClient.patch<Map<String, dynamic>>(
      ApiEndpoints.saleItems(saleId),
      data: {
        'remove': [itemId],
      },
    );
    return PosSale.fromJson(data);
  }

  Future<PosSale> clearDraft(String saleId) async {
    final sale = await getSale(saleId);
    if (sale.items.isEmpty) return sale;
    final data = await _apiClient.patch<Map<String, dynamic>>(
      ApiEndpoints.saleItems(saleId),
      data: {'remove': sale.items.map((item) => item.id).toList()},
    );
    return PosSale.fromJson(data);
  }

  Future<PosSale> getSale(String saleId) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.sale(saleId),
    );
    return PosSale.fromJson(data);
  }

  Future<PosSale> applyDiscount({
    required String saleId,
    double? amount,
    double? percent,
    String? reason,
    Map<String, String>? headers,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.saleDiscount(saleId),
      headers: headers,
      data: {
        'discount_amount': ?amount?.toStringAsFixed(2),
        'discount_percent': ?percent?.toString(),
        'reason': ?reason,
      },
    );
    return PosSale.fromJson(data);
  }

  Future<Map<String, dynamic>> paymentAttempt({
    required String saleId,
    required String method,
    required double amount,
    double? amountTendered,
  }) async {
    return _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.salePaymentAttempts(saleId),
      data: {
        'method': method,
        'amount': amount.toStringAsFixed(2),
        if (amountTendered != null)
          'amount_tendered': amountTendered.toStringAsFixed(2),
      },
    );
  }

  Future<PosSale> completeSale(String saleId) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.saleComplete(saleId),
    );
    return PosSale.fromJson(data);
  }

  Future<PosReceipt> getReceipt(String saleId) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.saleReceipt(saleId),
    );
    return PosReceipt.fromJson(data);
  }

  Future<void> discardDraft(String saleId) async {
    await _apiClient.delete<void>(ApiEndpoints.sale(saleId));
  }

  Future<void> enqueueOfflineSale({
    required String saleId,
    required String? note,
    required List<Map<String, dynamic>> items,
    required double discountAmount,
    required List<Map<String, dynamic>> payments,
  }) async {
    final deviceId = await _deviceId.getOrCreate();
    final transactionId = '$deviceId-${const Uuid().v4()}';
    await _offlineQueue.enqueueSale(
      clientTransactionId: transactionId,
      payload: {
        'client_transaction_id': transactionId,
        'device_id': deviceId,
        'idempotency_key': transactionId,
        'items': items,
        'discount_amount': discountAmount.toStringAsFixed(2),
        'payments': payments,
        if (note != null && note.isNotEmpty) 'note': note,
      },
    );
  }
}

final posRepositoryProvider = Provider<PosRepository>((ref) {
  return PosRepository(
    ref.watch(apiClientProvider),
    ref.watch(offlineQueueRepositoryProvider),
    ref.watch(deviceIdServiceProvider),
  );
});
