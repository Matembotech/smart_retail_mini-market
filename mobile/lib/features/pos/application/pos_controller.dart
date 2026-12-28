import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/network/connectivity_service.dart'
    show NetworkStatus, connectivityServiceProvider;
import '../data/pos_models.dart';
import '../data/pos_repository.dart';

class PosState {
  const PosState({
    this.products = const [],
    this.categories = const [],
    this.sale,
    this.receipt,
    this.isLoading = false,
    this.error,
  });

  final List<PosProduct> products;
  final List<PosCategory> categories;
  final PosSale? sale;
  final PosReceipt? receipt;
  final bool isLoading;
  final String? error;

  PosState copyWith({
    List<PosProduct>? products,
    List<PosCategory>? categories,
    PosSale? sale,
    PosReceipt? receipt,
    bool? isLoading,
    String? error,
    bool clearSale = false,
    bool clearReceipt = false,
  }) {
    return PosState(
      products: products ?? this.products,
      categories: categories ?? this.categories,
      sale: clearSale ? null : sale ?? this.sale,
      receipt: clearReceipt ? null : receipt ?? this.receipt,
      isLoading: isLoading ?? this.isLoading,
      error: error,
    );
  }
}

class BatchScanResult {
  const BatchScanResult({
    required this.addedCount,
    this.failedBarcodes = const <String>[],
    this.error,
  });

  final int addedCount;
  final List<String> failedBarcodes;
  final String? error;

  bool get hasFailures => failedBarcodes.isNotEmpty || error != null;
}

class _BarcodeResolveAttempt {
  const _BarcodeResolveAttempt({
    required this.code,
    this.resolution,
    this.error,
  });

  final String code;
  final BarcodeResolution? resolution;
  final ApiException? error;
}

class PosController extends Notifier<PosState> {
  @override
  PosState build() => const PosState();

  PosRepository get _repository => ref.read(posRepositoryProvider);

  Future<void>? _catalogueLoad;

  PosSale _localSaleWithItems(PosSale sale, List<PosSaleItem> items) {
    final subtotal = items.fold<double>(
      0,
      (total, item) => total + item.lineTotal,
    );
    final discount = sale.discountTotal > subtotal
        ? subtotal
        : sale.discountTotal;
    final grandTotal = subtotal - discount;
    return PosSale(
      id: sale.id,
      saleNumber: sale.saleNumber,
      status: sale.status,
      source: sale.source,
      subtotal: subtotal,
      discountTotal: discount,
      grandTotal: grandTotal,
      amountPaid: sale.amountPaid,
      amountDue: grandTotal - sale.amountPaid,
      items: List.unmodifiable(items),
      payments: sale.payments,
    );
  }

  Future<void> loadCatalogue({
    String? search,
    String? categoryId,
    bool force = false,
  }) async {
    final hasFilter =
        (search != null && search.trim().isNotEmpty) || categoryId != null;
    // Re-entering product search should be instant when the catalogue is
    // already in memory, and concurrent callers share one request.
    if (!force && !hasFilter && state.products.isNotEmpty) return;
    final inFlight = _catalogueLoad;
    if (inFlight != null) {
      await inFlight;
      return;
    }
    final future = _performLoadCatalogue(
      search: search,
      categoryId: categoryId,
    );
    _catalogueLoad = future;
    try {
      await future;
    } finally {
      if (identical(_catalogueLoad, future)) _catalogueLoad = null;
    }
  }

  Future<void> _performLoadCatalogue({
    String? search,
    String? categoryId,
  }) async {
    // Keep existing products visible during a background refresh instead of
    // flashing a full-screen spinner.
    final showBlockingLoader = state.products.isEmpty;
    state = state.copyWith(isLoading: showBlockingLoader, error: null);
    try {
      final results = await Future.wait([
        _repository.listProducts(search: search, categoryId: categoryId),
        if (state.categories.isEmpty) _repository.listCategories(),
      ]);
      state = state.copyWith(
        products: results[0] as List<PosProduct>,
        categories: results.length > 1
            ? results[1] as List<PosCategory>
            : state.categories,
        isLoading: false,
      );
    } on ApiException catch (error) {
      if (error.isNetworkError) {
        final cached = await _repository.cachedProducts();
        state = state.copyWith(
          products: cached,
          isLoading: false,
          error: 'Offline mode: showing cached products.',
        );
      } else {
        state = state.copyWith(isLoading: false, error: error.message);
      }
    } catch (_) {
      state = state.copyWith(
        isLoading: false,
        error: 'Could not load products.',
      );
    }
  }

  Future<bool> ensureDraft() async {
    if (state.sale != null && state.sale!.status == 'draft') return true;
    state = state.copyWith(isLoading: true, error: null);
    try {
      final sale = await _repository.createDraft();
      state = state.copyWith(sale: sale, isLoading: false);
      return true;
    } on ApiException catch (error) {
      if (error.isNetworkError) {
        final localSale = PosSale(
          id: const Uuid().v4(),
          saleNumber: 'OFFLINE-${DateTime.now().millisecondsSinceEpoch}',
          status: 'draft',
          source: 'offline',
          subtotal: 0,
          discountTotal: 0,
          grandTotal: 0,
          amountPaid: 0,
          amountDue: 0,
          items: const [],
          payments: const [],
        );
        state = state.copyWith(sale: localSale, isLoading: false);
        return true;
      }
      state = state.copyWith(isLoading: false, error: error.message);
      return false;
    }
  }

  Future<bool> addProduct(PosProduct product) async {
    if (!await ensureDraft()) return false;
    if (state.sale?.source == 'offline') {
      final sale = state.sale!;
      final existingIndex = sale.items.indexWhere(
        (item) => item.productId == product.id,
      );
      final items = List<PosSaleItem>.from(sale.items);
      if (existingIndex >= 0) {
        final existing = items[existingIndex];
        items[existingIndex] = PosSaleItem(
          id: existing.id,
          productId: existing.productId,
          productName: existing.productName,
          unitId: existing.unitId,
          unitSymbol: existing.unitSymbol,
          quantity: existing.quantity + 1,
          unitPrice: existing.unitPrice,
          lineTotal: (existing.quantity + 1) * existing.unitPrice,
        );
      } else {
        items.add(
          PosSaleItem(
            id: const Uuid().v4(),
            productId: product.id,
            productName: product.name,
            unitId: product.baseUnitId,
            unitSymbol: product.baseUnitSymbol,
            quantity: 1,
            unitPrice: product.baseSellingPrice,
            lineTotal: product.baseSellingPrice,
          ),
        );
      }
      state = state.copyWith(
        sale: _localSaleWithItems(sale, items),
        isLoading: false,
      );
      return true;
    }
    state = state.copyWith(isLoading: true, error: null);
    try {
      final sale = await _repository.addItem(
        saleId: state.sale!.id,
        productId: product.id,
        unitId: product.baseUnitId,
      );
      state = state.copyWith(sale: sale, isLoading: false);
      return true;
    } on ApiException catch (error) {
      state = state.copyWith(isLoading: false, error: error.message);
      return false;
    }
  }

  Future<bool> scanBarcode(String barcode) async {
    final result = await addBarcodes(<String>[barcode]);
    return result.addedCount > 0;
  }

  /// Adds all scanned barcodes to the draft sale as one batch.
  ///
  /// Duplicate scans become a single line with the summed quantity. If the
  /// server rejects the batch (for example because one barcode is unknown),
  /// unique barcodes are resolved in parallel so valid items still reach the
  /// cart and the unknown ones are reported back to the caller.
  Future<BatchScanResult> addBarcodes(List<String> barcodes) async {
    final codes = barcodes
        .map((code) => code.trim())
        .where((code) => code.isNotEmpty)
        .toList(growable: false);
    if (codes.isEmpty) return const BatchScanResult(addedCount: 0);
    if (!await ensureDraft()) {
      return BatchScanResult(
        addedCount: 0,
        error: state.error ?? 'Could not start a sale.',
      );
    }
    final sale = state.sale!;
    if (sale.source == 'offline') {
      const message =
          'Barcode scanning requires an internet connection. Reconnect and try again.';
      state = state.copyWith(isLoading: false, error: message);
      return const BatchScanResult(addedCount: 0, error: message);
    }

    final quantities = <String, int>{};
    for (final code in codes) {
      quantities.update(code, (value) => value + 1, ifAbsent: () => 1);
    }

    state = state.copyWith(isLoading: true, error: null);
    try {
      final updated = await _repository.addBarcodeItems(
        saleId: sale.id,
        quantities: quantities,
      );
      state = state.copyWith(sale: updated, isLoading: false);
      return BatchScanResult(addedCount: codes.length);
    } on ApiException catch (error) {
      if (error.isNetworkError) {
        state = state.copyWith(isLoading: false, error: error.message);
        return BatchScanResult(addedCount: 0, error: error.message);
      }

      final uniqueCodes = quantities.keys.toList(growable: false);
      final attempts = await Future.wait(
        uniqueCodes.map((code) async {
          try {
            return _BarcodeResolveAttempt(
              code: code,
              resolution: await _repository.resolveBarcode(code),
            );
          } on ApiException catch (resolveError) {
            return _BarcodeResolveAttempt(code: code, error: resolveError);
          } catch (_) {
            return _BarcodeResolveAttempt(code: code);
          }
        }),
      );
      final resolved = attempts
          .where((attempt) => attempt.resolution != null)
          .toList(growable: false);
      final failedCodes = <String>[
        for (final attempt in attempts)
          if (attempt.resolution == null) attempt.code,
      ];

      if (resolved.isEmpty) {
        final message = error.message.isNotEmpty
            ? error.message
            : 'Barcode not found.';
        state = state.copyWith(isLoading: false, error: message);
        return BatchScanResult(
          addedCount: 0,
          failedBarcodes: failedCodes,
          error: message,
        );
      }

      final lines = <Map<String, Object?>>[
        for (final attempt in resolved)
          {
            'product_id': attempt.resolution!.product.id,
            'unit_id': attempt.resolution!.unitId,
            'quantity': quantities[attempt.code]!.toStringAsFixed(4),
          },
      ];
      try {
        final updated = await _repository.addItems(saleId: sale.id, add: lines);
        final addedCount = resolved.fold<int>(
          0,
          (total, attempt) => total + quantities[attempt.code]!,
        );
        state = state.copyWith(
          sale: updated,
          isLoading: false,
          error: failedCodes.isEmpty ? null : 'Some barcodes were not found.',
        );
        return BatchScanResult(
          addedCount: addedCount,
          failedBarcodes: failedCodes,
        );
      } on ApiException catch (addError) {
        state = state.copyWith(isLoading: false, error: addError.message);
        return BatchScanResult(
          addedCount: 0,
          failedBarcodes: failedCodes,
          error: addError.message,
        );
      }
    }
  }

  Future<bool> updateItem(PosSaleItem item, double quantity) async {
    if (state.sale == null) return false;
    if (state.sale?.source == 'offline') {
      final items = state.sale!.items
          .map(
            (current) => current.id == item.id
                ? PosSaleItem(
                    id: current.id,
                    productId: current.productId,
                    productName: current.productName,
                    unitId: current.unitId,
                    unitSymbol: current.unitSymbol,
                    quantity: quantity,
                    unitPrice: current.unitPrice,
                    lineTotal: quantity * current.unitPrice,
                  )
                : current,
          )
          .toList();
      state = state.copyWith(sale: _localSaleWithItems(state.sale!, items));
      return true;
    }
    state = state.copyWith(isLoading: true, error: null);
    try {
      final sale = await _repository.updateItem(
        saleId: state.sale!.id,
        itemId: item.id,
        quantity: quantity,
      );
      state = state.copyWith(sale: sale, isLoading: false);
      return true;
    } on ApiException catch (error) {
      state = state.copyWith(isLoading: false, error: error.message);
      return false;
    }
  }

  Future<bool> removeItem(PosSaleItem item) async {
    if (state.sale == null) return false;
    if (state.sale?.source == 'offline') {
      final items = state.sale!.items
          .where((current) => current.id != item.id)
          .toList();
      state = state.copyWith(sale: _localSaleWithItems(state.sale!, items));
      return true;
    }
    state = state.copyWith(isLoading: true, error: null);
    try {
      final sale = await _repository.removeItem(
        saleId: state.sale!.id,
        itemId: item.id,
      );
      state = state.copyWith(sale: sale, isLoading: false);
      return true;
    } on ApiException catch (error) {
      state = state.copyWith(isLoading: false, error: error.message);
      return false;
    }
  }

  Future<bool> clearSale() async {
    if (state.sale == null) return true;
    if (state.sale?.source == 'offline') {
      state = state.copyWith(sale: _localSaleWithItems(state.sale!, const []));
      return true;
    }
    state = state.copyWith(isLoading: true, error: null);
    try {
      final sale = await _repository.clearDraft(state.sale!.id);
      state = state.copyWith(sale: sale, isLoading: false);
      return true;
    } on ApiException catch (error) {
      state = state.copyWith(isLoading: false, error: error.message);
      return false;
    }
  }

  Future<bool> applyDiscount(
    double amount, {
    String? reason,
    String? reauthToken,
  }) async {
    if (state.sale == null) return false;
    if (state.sale?.source == 'offline') {
      final sale = state.sale!;
      final discount = amount > sale.subtotal ? sale.subtotal : amount;
      final grandTotal = sale.subtotal - discount;
      state = state.copyWith(
        sale: PosSale(
          id: sale.id,
          saleNumber: sale.saleNumber,
          status: sale.status,
          source: sale.source,
          subtotal: sale.subtotal,
          discountTotal: discount,
          grandTotal: grandTotal,
          amountPaid: sale.amountPaid,
          amountDue: grandTotal,
          items: sale.items,
          payments: sale.payments,
        ),
      );
      return true;
    }
    // Discount changes prices — require network connectivity.
    final connectivity = ref.read(connectivityServiceProvider);
    final status = await connectivity.check();
    if (status == NetworkStatus.offline) {
      state = state.copyWith(
        isLoading: false,
        error: 'Price changes require a network connection. Please reconnect and try again.',
      );
      return false;
    }
    state = state.copyWith(isLoading: true, error: null);
    try {
      final sale = await _repository.applyDiscount(
        saleId: state.sale!.id,
        amount: amount,
        reason: reason,
        headers: reauthToken != null
            ? <String, String>{'X-Reauth-Token': reauthToken}
            : null,
      );
      state = state.copyWith(sale: sale, isLoading: false);
      return true;
    } on ApiException catch (error) {
      state = state.copyWith(isLoading: false, error: error.message);
      return false;
    }
  }

  Future<bool> confirmPayment({
    required String method,
    required double amount,
    double? amountTendered,
  }) async {
    final sale = state.sale;
    if (sale == null) return false;

    state = state.copyWith(isLoading: true, error: null);
    try {
      await _repository.paymentAttempt(
        saleId: sale.id,
        method: method,
        amount: amount,
        amountTendered: amountTendered,
      );
      final updated = await _repository.getSale(sale.id);
      state = state.copyWith(sale: updated, isLoading: false);

      if (method == 'cash') {
        final completed = await _repository.completeSale(sale.id);
        final receipt = await _repository.getReceipt(sale.id);
        state = state.copyWith(
          sale: completed,
          receipt: receipt,
          isLoading: false,
        );
        return true;
      }

      state = state.copyWith(
        error: 'Payment is pending provider verification. The sale will complete after confirmation.',
        isLoading: false,
      );
      return false;
    } on ApiException catch (error) {
      if (error.isNetworkError) {
        await _repository.enqueueOfflineSale(
          saleId: sale.id,
          note: null,
          discountAmount: sale.discountTotal,
          items: sale.items
              .map(
                (item) => {
                  'product_id': item.productId,
                  'unit_id': item.unitId,
                  'quantity': item.quantity.toStringAsFixed(4),
                  'unit_price': item.unitPrice.toStringAsFixed(2),
                },
              )
              .toList(),
          payments: [
            {
              'method': method,
              'amount': amount.toStringAsFixed(2),
              if (amountTendered != null)
                'amount_tendered': amountTendered.toStringAsFixed(2),
            },
          ],
        );
        state = state.copyWith(
          isLoading: false,
          error: 'No server connection. Sale was queued for offline sync.',
        );
        return true;
      }
      state = state.copyWith(isLoading: false, error: error.message);
      return false;
    }
  }

  Future<void> loadReceipt(String saleId) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final receipt = await _repository.getReceipt(saleId);
      state = state.copyWith(receipt: receipt, isLoading: false);
    } on ApiException catch (error) {
      state = state.copyWith(isLoading: false, error: error.message);
    }
  }

  void resetAfterReceipt() {
    state = const PosState();
  }

  void clearError() {
    state = state.copyWith(error: null);
  }
}

final posControllerProvider = NotifierProvider<PosController, PosState>(
  PosController.new,
);
