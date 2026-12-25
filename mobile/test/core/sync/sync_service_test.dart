import 'dart:async';
import 'dart:convert';

import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/database/app_database.dart';
import 'package:smart_retail_pos/core/network/api_endpoints.dart';
import 'package:smart_retail_pos/core/network/api_exception.dart';
import 'package:smart_retail_pos/core/storage/offline_queue_repository.dart';
import 'package:smart_retail_pos/core/sync/sync_service.dart';

import '../../support/fake_api_client.dart';

void main() {
  group('SyncService', () {
    late AppDatabase db;
    late OfflineQueueRepository queue;
    late FakeApiClient api;
    late SyncService service;

    setUp(() {
      db = AppDatabase(NativeDatabase.memory());
      queue = OfflineQueueRepository(db);
      api = FakeApiClient();
      service = SyncService(apiClient: api, queue: queue);
    });

    tearDown(() async {
      await db.close();
    });

    Future<void> enqueue(String id, {Map<String, dynamic>? payload}) {
      return queue.enqueueSale(
        clientTransactionId: id,
        payload: <String, dynamic>{
          'client_transaction_id': id,
          'device_id': 'device-1',
          'items': <Map<String, dynamic>>[
            <String, dynamic>{'product_id': 'p-1', 'quantity': '1'},
          ],
          'payments': <Map<String, dynamic>>[
            <String, dynamic>{'method': 'cash', 'amount': '1000.00'},
          ],
          ...?payload,
        },
      );
    }

    Future<PendingSale> row(String id) {
      return (db.select(
        db.pendingSales,
      )..where((table) => table.clientTransactionId.equals(id))).getSingle();
    }

    test('does nothing when the queue is empty', () async {
      final result = await service.syncPendingSales();

      expect(result.processed, 0);
      expect(result.hasFailures, isFalse);
      expect(api.requests, isEmpty);
    });

    test('submits queued sales and marks them synced', () async {
      await enqueue('txn-1');
      api.stub('POST', ApiEndpoints.syncSales, (request) async {
        final body = request.data! as Map<String, dynamic>;
        expect(body['client_transaction_id'], 'txn-1');
        expect(body['device_id'], 'device-1');
        return <String, dynamic>{
          'message': 'Sale accepted.',
          'replayed': false,
          'operation': <String, dynamic>{
            'id': 'op-1',
            'client_transaction_id': 'txn-1',
            'status': 'synced',
          },
        };
      });

      final result = await service.syncPendingSales();

      expect(result.synced, 1);
      expect(result.conflicts, 0);
      expect(result.failed, 0);
      expect(result.hasFailures, isFalse);
      expect(await queue.pendingCount(), 0);
      final stored = await row('txn-1');
      expect(stored.status, PendingSaleStatus.synced);
      expect(stored.syncedAt, isNotNull);
      expect(api.calls('POST', ApiEndpoints.syncSales), 1);
    });

    test('records server-side conflicts with the conflict reason', () async {
      await enqueue('txn-1');
      api.stubValue('POST', ApiEndpoints.syncSales, <String, dynamic>{
        'message': 'Conflict queued for review.',
        'replayed': false,
        'operation': <String, dynamic>{
          'id': 'op-1',
          'client_transaction_id': 'txn-1',
          'status': 'conflict',
          'conflict_reason': 'Price changed on the server.',
        },
      });

      final result = await service.syncPendingSales();

      expect(result.conflicts, 1);
      expect(result.hasFailures, isTrue);
      final stored = await row('txn-1');
      expect(stored.status, PendingSaleStatus.conflict);
      expect(stored.lastError, 'Price changed on the server.');
    });

    test('records server-side rejections as failed', () async {
      await enqueue('txn-1');
      api.stubValue('POST', ApiEndpoints.syncSales, <String, dynamic>{
        'message': 'Sale failed validation.',
        'replayed': false,
        'operation': <String, dynamic>{
          'id': 'op-1',
          'client_transaction_id': 'txn-1',
          'status': 'failed',
          'error_code': 'INSUFFICIENT_STOCK',
        },
      });

      final result = await service.syncPendingSales();

      expect(result.failed, 1);
      final stored = await row('txn-1');
      expect(stored.status, PendingSaleStatus.failed);
      expect(stored.lastError, 'INSUFFICIENT_STOCK');
    });

    test('maps SYNC_CONFLICT API errors to the conflict queue', () async {
      await enqueue('txn-1');
      api.stub(
        'POST',
        ApiEndpoints.syncSales,
        (_) async => throw const ApiException(
          code: ApiErrorCode.syncConflict,
          message: 'Stock is no longer available.',
          statusCode: 409,
        ),
      );

      final result = await service.syncPendingSales();

      expect(result.conflicts, 1);
      expect(result.failed, 0);
      final stored = await row('txn-1');
      expect(stored.status, PendingSaleStatus.conflict);
      expect(stored.lastError, 'Stock is no longer available.');
    });

    test(
      'keeps sales pending after network failures for later retries',
      () async {
        await enqueue('txn-1');
        api.stub(
          'POST',
          ApiEndpoints.syncSales,
          (_) async => throw const ApiException(
            code: ApiErrorCode.networkError,
            message: 'Cannot reach the server.',
          ),
        );

        final result = await service.syncPendingSales();

        expect(result.failed, 1);
        expect(result.synced, 0);
        expect(await queue.pendingCount(), 1);
        final stored = await row('txn-1');
        expect(stored.status, PendingSaleStatus.pending);
        expect(stored.attempts, 1);
        expect(stored.lastError, 'Cannot reach the server.');
      },
    );

    test('processes all pending sales in creation order', () async {
      await enqueue('txn-1');
      await enqueue('txn-2');
      final seen = <String>[];
      api.stub('POST', ApiEndpoints.syncSales, (request) async {
        final body = request.data! as Map<String, dynamic>;
        final id = body['client_transaction_id']! as String;
        seen.add(id);
        return <String, dynamic>{
          'operation': <String, dynamic>{
            'client_transaction_id': id,
            'status': 'synced',
          },
        };
      });

      final result = await service.syncPendingSales();

      expect(result.synced, 2);
      expect(seen, <String>['txn-1', 'txn-2']);
      expect(await queue.pendingCount(), 0);
    });

    test('shares one in-flight drain between concurrent callers', () async {
      await enqueue('txn-1');
      final gate = Completer<void>();
      api.stub('POST', ApiEndpoints.syncSales, (request) async {
        await gate.future;
        return <String, dynamic>{
          'operation': <String, dynamic>{'status': 'synced'},
        };
      });

      final first = service.syncPendingSales();
      final second = service.syncPendingSales();
      gate.complete();
      final results = await Future.wait(<Future<SyncRunResult>>[first, second]);

      expect(results.first.synced, 1);
      expect(results[1].synced, 1);
      expect(api.calls('POST', ApiEndpoints.syncSales), 1);
    });

    test('decodes the stored payload before submitting', () async {
      await enqueue(
        'txn-1',
        payload: <String, dynamic>{'note': 'Offline sale'},
      );
      late Map<String, dynamic> sent;
      api.stub('POST', ApiEndpoints.syncSales, (request) async {
        sent = request.data! as Map<String, dynamic>;
        return <String, dynamic>{
          'operation': <String, dynamic>{'status': 'synced'},
        };
      });

      await service.syncPendingSales();

      expect(sent['note'], 'Offline sale');
      final stored = await row('txn-1');
      expect(jsonDecode(stored.payloadJson)['note'], 'Offline sale');
    });
  });
}
