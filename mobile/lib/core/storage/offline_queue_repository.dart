import 'dart:convert';

import 'package:drift/drift.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../database/app_database.dart';

abstract final class PendingSaleStatus {
  static const String pending = 'pending';
  static const String synced = 'synced';
  static const String conflict = 'conflict';
  static const String failed = 'failed';
}

/// Persistence boundary for the offline sale queue and cached catalogue.
class OfflineQueueRepository {
  OfflineQueueRepository(this._db);

  final AppDatabase _db;

  Future<void> enqueueSale({
    required String clientTransactionId,
    required Map<String, dynamic> payload,
  }) async {
    final now = DateTime.now();
    await _db
        .into(_db.pendingSales)
        .insertOnConflictUpdate(
          PendingSalesCompanion.insert(
            clientTransactionId: clientTransactionId,
            payloadJson: jsonEncode(payload),
            status: const Value(PendingSaleStatus.pending),
            createdAt: now,
            updatedAt: now,
          ),
        );
  }

  Future<List<PendingSale>> pendingSales() {
    return (_db.select(_db.pendingSales)
          ..where((t) => t.status.equals(PendingSaleStatus.pending))
          ..orderBy([
            (t) => OrderingTerm.asc(t.createdAt),
            // Drift stores DateTime with second precision by default, so the
            // transaction id provides a deterministic tie-breaker.
            (t) => OrderingTerm.asc(t.clientTransactionId),
          ]))
        .get();
  }

  Future<int> pendingCount() async {
    final count = _db.pendingSales.clientTransactionId.count();
    final query = _db.selectOnly(_db.pendingSales)
      ..addColumns([count])
      ..where(_db.pendingSales.status.equals(PendingSaleStatus.pending));
    final row = await query.getSingle();
    return row.read(count) ?? 0;
  }

  Stream<int> watchPendingCount() {
    final count = _db.pendingSales.clientTransactionId.count();
    final query = _db.selectOnly(_db.pendingSales)
      ..addColumns([count])
      ..where(_db.pendingSales.status.equals(PendingSaleStatus.pending));
    return query.watchSingle().map((row) => row.read(count) ?? 0);
  }

  Future<void> markAttempt(String clientTransactionId, String error) {
    return _db.transaction(() async {
      final row =
          await (_db.select(_db.pendingSales)..where(
                (t) => t.clientTransactionId.equals(clientTransactionId),
              ))
              .getSingleOrNull();
      if (row == null) return;
      await (_db.update(
        _db.pendingSales,
      )..where((t) => t.clientTransactionId.equals(clientTransactionId))).write(
        PendingSalesCompanion(
          attempts: Value(row.attempts + 1),
          lastError: Value(error),
          updatedAt: Value(DateTime.now()),
        ),
      );
    });
  }

  Future<void> markSynced(String clientTransactionId) {
    final now = DateTime.now();
    return (_db.update(
      _db.pendingSales,
    )..where((t) => t.clientTransactionId.equals(clientTransactionId))).write(
      PendingSalesCompanion(
        status: const Value(PendingSaleStatus.synced),
        lastError: const Value(null),
        updatedAt: Value(now),
        syncedAt: Value(now),
      ),
    );
  }

  Future<void> markConflict(String clientTransactionId, String reason) {
    final now = DateTime.now();
    return (_db.update(
      _db.pendingSales,
    )..where((t) => t.clientTransactionId.equals(clientTransactionId))).write(
      PendingSalesCompanion(
        status: const Value(PendingSaleStatus.conflict),
        lastError: Value(reason),
        updatedAt: Value(now),
      ),
    );
  }

  Future<void> markFailed(String clientTransactionId, String error) {
    return _db.transaction(() async {
      final row =
          await (_db.select(_db.pendingSales)..where(
                (t) => t.clientTransactionId.equals(clientTransactionId),
              ))
              .getSingleOrNull();
      if (row == null) return;
      await (_db.update(
        _db.pendingSales,
      )..where((t) => t.clientTransactionId.equals(clientTransactionId))).write(
        PendingSalesCompanion(
          status: const Value(PendingSaleStatus.failed),
          attempts: Value(row.attempts + 1),
          lastError: Value(error),
          updatedAt: Value(DateTime.now()),
        ),
      );
    });
  }

  // --------------------------------------------------------------------------
  // Catalogue cache
  // --------------------------------------------------------------------------
  Future<void> upsertCachedProduct({
    required String id,
    required String name,
    String? barcode,
    required Map<String, dynamic> payload,
  }) {
    return _db
        .into(_db.cachedProducts)
        .insertOnConflictUpdate(
          CachedProductsCompanion.insert(
            id: id,
            name: name,
            barcode: Value(barcode),
            payloadJson: jsonEncode(payload),
            updatedAt: DateTime.now(),
          ),
        );
  }

  /// Replaces/inserts a whole catalogue snapshot in a single batch transaction.
  ///
  /// Caching a 200-product catalogue one round trip per row made POS screens
  /// slow to settle on low-end devices. A batch performs the same work with a
  /// single database transaction.
  Future<void> upsertCachedProducts(
    Iterable<
      ({String id, String name, String? barcode, Map<String, dynamic> payload})
    >
    products,
  ) async {
    final now = DateTime.now();
    final rows = <CachedProductsCompanion>[
      for (final product in products)
        CachedProductsCompanion.insert(
          id: product.id,
          name: product.name,
          barcode: Value(product.barcode),
          payloadJson: jsonEncode(product.payload),
          updatedAt: now,
        ),
    ];
    if (rows.isEmpty) return;
    await _db.batch((batch) {
      batch.insertAllOnConflictUpdate(_db.cachedProducts, rows);
    });
  }

  Future<List<CachedProduct>> cachedProducts() {
    return (_db.select(
      _db.cachedProducts,
    )..orderBy([(t) => OrderingTerm.asc(t.name)])).get();
  }

  Future<void> clearProductCache() => _db.delete(_db.cachedProducts).go();

  // --------------------------------------------------------------------------
  // App settings
  // --------------------------------------------------------------------------
  Future<String?> getSetting(String key) async {
    final row = await (_db.select(
      _db.appSettings,
    )..where((t) => t.key.equals(key))).getSingleOrNull();
    return row?.value;
  }

  Future<void> setSetting(String key, String value) {
    return _db
        .into(_db.appSettings)
        .insertOnConflictUpdate(AppSetting(key: key, value: value));
  }
}

final offlineQueueRepositoryProvider = Provider<OfflineQueueRepository>(
  (ref) => OfflineQueueRepository(ref.watch(appDatabaseProvider)),
);

final pendingCountProvider = StreamProvider<int>((ref) {
  return ref.watch(offlineQueueRepositoryProvider).watchPendingCount();
});
