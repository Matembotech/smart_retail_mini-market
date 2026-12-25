import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/auth/application/auth_providers.dart';
import '../network/api_client.dart';
import '../network/api_endpoints.dart';
import '../network/api_exception.dart';
import '../storage/offline_queue_repository.dart';

/// Outcome of one offline queue drain.
class SyncRunResult {
  const SyncRunResult({this.synced = 0, this.conflicts = 0, this.failed = 0});

  final int synced;
  final int conflicts;
  final int failed;

  int get processed => synced + conflicts + failed;
  bool get hasFailures => conflicts > 0 || failed > 0;
}

/// Drains locally queued sales through `POST /api/v1/sync/sales`.
class SyncService {
  SyncService({required this._apiClient, required this._queue});

  final ApiClient _apiClient;
  final OfflineQueueRepository _queue;
  Future<SyncRunResult>? _inFlight;

  Future<SyncRunResult> syncPendingSales() {
    final current = _inFlight;
    if (current != null) return current;
    final future = _drainQueue();
    _inFlight = future;
    return future.whenComplete(() {
      _inFlight = null;
    });
  }

  Future<SyncRunResult> _drainQueue() async {
    final pending = await _queue.pendingSales();
    var synced = 0;
    var conflicts = 0;
    var failed = 0;

    for (final entry in pending) {
      final id = entry.clientTransactionId;
      try {
        final payload = jsonDecode(entry.payloadJson) as Map<String, dynamic>;
        final response = await _apiClient.post<Map<String, dynamic>>(
          ApiEndpoints.syncSales,
          data: payload,
        );
        final operation = response['operation'];
        final status = operation is Map
            ? operation['status']?.toString()
            : null;
        final conflictReason = operation is Map
            ? operation['conflict_reason']?.toString()
            : null;

        if (status == 'conflict') {
          await _queue.markConflict(
            id,
            conflictReason ?? 'Sale conflicted during sync and needs review.',
          );
          conflicts += 1;
        } else if (status == 'failed') {
          final error = operation is Map
              ? operation['error_code']?.toString()
              : null;
          await _queue.markFailed(id, error ?? 'The server rejected the sale.');
          failed += 1;
        } else {
          await _queue.markSynced(id);
          synced += 1;
        }
      } on ApiException catch (error) {
        final isConflict =
            error.code == ApiErrorCode.syncConflict ||
            error.code == ApiErrorCode.idempotencyConflict ||
            error.statusCode == 409;
        if (isConflict) {
          await _queue.markConflict(id, error.message);
          conflicts += 1;
        } else {
          await _queue.markAttempt(id, error.message);
          failed += 1;
        }
      } catch (error) {
        await _queue.markAttempt(id, error.toString());
        failed += 1;
      }
    }

    return SyncRunResult(synced: synced, conflicts: conflicts, failed: failed);
  }
}

final syncServiceProvider = Provider<SyncService>((ref) {
  return SyncService(
    apiClient: ref.watch(apiClientProvider),
    queue: ref.watch(offlineQueueRepositoryProvider),
  );
});
