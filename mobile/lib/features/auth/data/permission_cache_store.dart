import 'dart:convert';

import 'package:drift/drift.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/app_database.dart';
import '../domain/auth_models.dart';

@immutable
class CachedPermissions {
  const CachedPermissions({
    required this.userId,
    required this.permissions,
    required this.syncedAt,
  });

  final String userId;
  final Set<PermissionCode> permissions;
  final DateTime syncedAt;
}

/// Persists employee permissions per user ID inside the existing Drift
/// `AppSettings` table (keeping schema version 1 intact).
///
/// Entries are strictly scoped by `userId` so permissions from one employee
/// can never be reused for another employee on the same device.
class PermissionCacheStore {
  PermissionCacheStore(this._database);

  static const String _keyPrefix = 'employee_permissions:';

  final AppDatabase _database;

  String _keyForUser(String userId) => '$_keyPrefix$userId';

  Future<void> save({
    required String userId,
    required Iterable<PermissionCode> permissions,
    DateTime? syncedAt,
  }) async {
    if (userId.trim().isEmpty) return;
    final payload = jsonEncode(<String, dynamic>{
      'user_id': userId,
      'permissions': permissions.map((p) => p.wireValue).toSet().toList()
        ..sort(),
      'synced_at': (syncedAt ?? DateTime.now().toUtc())
          .toUtc()
          .toIso8601String(),
    });
    await _database
        .into(_database.appSettings)
        .insertOnConflictUpdate(
          AppSettingsCompanion.insert(key: _keyForUser(userId), value: payload),
        );
  }

  Future<CachedPermissions?> load(String userId) async {
    if (userId.trim().isEmpty) return null;
    try {
      final row =
          await (_database.select(_database.appSettings)
                ..where((table) => table.key.equals(_keyForUser(userId))))
              .getSingleOrNull();
      if (row == null || row.value.isEmpty) return null;

      final decoded = jsonDecode(row.value);
      if (decoded is! Map) return null;

      final storedUserId = decoded['user_id']?.toString();
      if (storedUserId != userId) return null;

      final rawList = decoded['permissions'];
      final permissions = <PermissionCode>{};
      if (rawList is List) {
        for (final entry in rawList) {
          final parsed = PermissionCode.fromWire(entry);
          if (parsed != null) permissions.add(parsed);
        }
      }

      final syncedAt =
          DateTime.tryParse(decoded['synced_at']?.toString() ?? '') ??
          DateTime.now().toUtc();

      return CachedPermissions(
        userId: storedUserId!,
        permissions: Set.unmodifiable(permissions),
        syncedAt: syncedAt,
      );
    } catch (_) {
      return null;
    }
  }

  Future<void> clearForUser(String userId) async {
    if (userId.trim().isEmpty) return;
    await (_database.delete(
      _database.appSettings,
    )..where((table) => table.key.equals(_keyForUser(userId)))).go();
  }

  Future<void> clearAll() async {
    await (_database.delete(
      _database.appSettings,
    )..where((table) => table.key.like('$_keyPrefix%'))).go();
  }
}

final permissionCacheStoreProvider = Provider<PermissionCacheStore>(
  (ref) => PermissionCacheStore(ref.watch(appDatabaseProvider)),
);
