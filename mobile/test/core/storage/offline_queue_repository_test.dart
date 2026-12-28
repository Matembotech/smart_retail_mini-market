import 'dart:convert';

import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/database/app_database.dart';
import 'package:smart_retail_pos/core/storage/offline_queue_repository.dart';

void main() {
  group('OfflineQueueRepository', () {
    late AppDatabase db;
    late OfflineQueueRepository repository;

    setUp(() {
      db = AppDatabase(NativeDatabase.memory());
      repository = OfflineQueueRepository(db);
    });

    tearDown(() async {
      await db.close();
    });

    Future<PendingSale> saleRow(String id) {
      return (db.select(
        db.pendingSales,
      )..where((table) => table.clientTransactionId.equals(id))).getSingle();
    }

    test('enqueues pending sales and exposes the payload', () async {
      await repository.enqueueSale(
        clientTransactionId: 'txn-1',
        payload: <String, dynamic>{
          'client_transaction_id': 'txn-1',
          'items': <Map<String, dynamic>>[
            <String, dynamic>{'product_id': 'p-1', 'quantity': '2'},
          ],
        },
      );
      await repository.enqueueSale(
        clientTransactionId: 'txn-2',
        payload: <String, dynamic>{'client_transaction_id': 'txn-2'},
      );

      final pending = await repository.pendingSales();
      expect(pending.map((row) => row.clientTransactionId), <String>[
        'txn-1',
        'txn-2',
      ]);
      expect(pending.first.status, PendingSaleStatus.pending);
      expect(pending.first.attempts, 0);
      expect(await repository.pendingCount(), 2);
      expect(await repository.watchPendingCount().first, 2);

      final payload =
          jsonDecode(pending.first.payloadJson) as Map<String, dynamic>;
      expect(payload['items'], hasLength(1));
    });

    test(
      're-enqueuing the same transaction id updates the existing row',
      () async {
        await repository.enqueueSale(
          clientTransactionId: 'txn-1',
          payload: <String, dynamic>{'version': 1},
        );
        await repository.enqueueSale(
          clientTransactionId: 'txn-1',
          payload: <String, dynamic>{'version': 2},
        );

        final pending = await repository.pendingSales();
        expect(pending, hasLength(1));
        final payload =
            jsonDecode(pending.single.payloadJson) as Map<String, dynamic>;
        expect(payload['version'], 2);
      },
    );

    test('markAttempt keeps the sale pending and records the error', () async {
      await repository.enqueueSale(
        clientTransactionId: 'txn-1',
        payload: <String, dynamic>{},
      );

      await repository.markAttempt('txn-1', 'Network unreachable');
      await repository.markAttempt('txn-1', 'Timeout');

      final row = await saleRow('txn-1');
      expect(row.status, PendingSaleStatus.pending);
      expect(row.attempts, 2);
      expect(row.lastError, 'Timeout');
      expect(await repository.pendingCount(), 1);
    });

    test('markSynced removes the sale from the pending queue', () async {
      await repository.enqueueSale(
        clientTransactionId: 'txn-1',
        payload: <String, dynamic>{},
      );
      await repository.markAttempt('txn-1', 'Temporary failure');
      await repository.markSynced('txn-1');

      final row = await saleRow('txn-1');
      expect(row.status, PendingSaleStatus.synced);
      expect(row.lastError, isNull);
      expect(row.syncedAt, isNotNull);
      expect(await repository.pendingCount(), 0);
      expect(await repository.pendingSales(), isEmpty);
    });

    test(
      'markConflict stores the conflict reason and stops retrying',
      () async {
        await repository.enqueueSale(
          clientTransactionId: 'txn-1',
          payload: <String, dynamic>{},
        );

        await repository.markConflict('txn-1', 'Price changed on the server.');

        final row = await saleRow('txn-1');
        expect(row.status, PendingSaleStatus.conflict);
        expect(row.lastError, 'Price changed on the server.');
        expect(await repository.pendingCount(), 0);
      },
    );

    test(
      'markFailed increments attempts and classifies the sale as failed',
      () async {
        await repository.enqueueSale(
          clientTransactionId: 'txn-1',
          payload: <String, dynamic>{},
        );
        await repository.markAttempt('txn-1', 'Temporary failure');

        await repository.markFailed('txn-1', 'INVALID_SALE');

        final row = await saleRow('txn-1');
        expect(row.status, PendingSaleStatus.failed);
        expect(row.attempts, 2);
        expect(row.lastError, 'INVALID_SALE');
        expect(await repository.pendingCount(), 0);
      },
    );

    test('updating a missing sale row is a safe no-op', () async {
      await repository.markAttempt('missing', 'ignored');
      await repository.markFailed('missing', 'ignored');
      await repository.markSynced('missing');
      await repository.markConflict('missing', 'ignored');

      expect(await repository.pendingCount(), 0);
    });

    test('caches, updates and clears catalogue products', () async {
      await repository.upsertCachedProduct(
        id: 'p-1',
        name: 'Sugar 1kg',
        barcode: '123456',
        payload: <String, dynamic>{'id': 'p-1', 'selling_price': '3200.00'},
      );
      await repository.upsertCachedProduct(
        id: 'p-2',
        name: 'Cooking Oil 1L',
        payload: <String, dynamic>{'id': 'p-2'},
      );

      var cached = await repository.cachedProducts();
      expect(cached.map((product) => product.name), <String>[
        'Cooking Oil 1L',
        'Sugar 1kg',
      ]);

      await repository.upsertCachedProduct(
        id: 'p-1',
        name: 'Sugar 2kg',
        barcode: '654321',
        payload: <String, dynamic>{'id': 'p-1', 'selling_price': '6100.00'},
      );

      cached = await repository.cachedProducts();
      expect(cached, hasLength(2));
      final sugar = cached.firstWhere((product) => product.id == 'p-1');
      expect(sugar.name, 'Sugar 2kg');
      expect(sugar.barcode, '654321');
      final payload = jsonDecode(sugar.payloadJson) as Map<String, dynamic>;
      expect(payload['selling_price'], '6100.00');

      await repository.clearProductCache();
      expect(await repository.cachedProducts(), isEmpty);
    });

    test('caches a product batch and updates existing rows', () async {
      await repository.upsertCachedProducts([
        (
          id: 'p-1',
          name: 'Sugar 1kg',
          barcode: null,
          payload: <String, dynamic>{'id': 'p-1', 'name': 'Sugar 1kg'},
        ),
        (
          id: 'p-2',
          name: 'Cooking Oil 1L',
          barcode: null,
          payload: <String, dynamic>{'id': 'p-2', 'name': 'Cooking Oil 1L'},
        ),
      ]);

      var cached = await repository.cachedProducts();
      expect(cached, hasLength(2));

      await repository.upsertCachedProducts([
        (
          id: 'p-1',
          name: 'Sugar 2kg',
          barcode: '654321',
          payload: <String, dynamic>{'id': 'p-1', 'name': 'Sugar 2kg'},
        ),
      ]);

      cached = await repository.cachedProducts();
      expect(cached, hasLength(2));
      final sugar = cached.firstWhere((product) => product.id == 'p-1');
      expect(sugar.name, 'Sugar 2kg');
      expect(sugar.barcode, '654321');
    });

    test('stores and updates app settings', () async {
      expect(await repository.getSetting('last_sync_at'), isNull);

      await repository.setSetting('last_sync_at', '2026-12-20T08:00:00Z');
      expect(
        await repository.getSetting('last_sync_at'),
        '2026-12-20T08:00:00Z',
      );

      await repository.setSetting('last_sync_at', '2026-12-21T08:00:00Z');
      expect(
        await repository.getSetting('last_sync_at'),
        '2026-12-21T08:00:00Z',
      );
    });
  });
}
