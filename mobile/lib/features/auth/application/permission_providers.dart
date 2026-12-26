import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../data/permission_cache_store.dart';
import '../domain/auth_models.dart';
import 'auth_providers.dart';

enum PermissionSyncStatus { initial, loading, loaded, error }

/// Immutable snapshot of the currently authenticated user's permissions.
///
/// Owners always pass permission checks (`isOwner == true`). Employees only
/// have the exact permissions returned by the backend (never hardcoded).
@immutable
class PermissionState {
  const PermissionState({
    required this.userId,
    required this.isOwner,
    required this.permissions,
    required this.status,
    this.lastSyncedAt,
    this.isFromCache = false,
    this.errorMessage,
    this.sessionExpired = false,
  });

  const PermissionState.empty()
    : userId = null,
      isOwner = false,
      permissions = const <PermissionCode>{},
      status = PermissionSyncStatus.initial,
      lastSyncedAt = null,
      isFromCache = false,
      errorMessage = null,
      sessionExpired = false;

  final String? userId;
  final bool isOwner;
  final Set<PermissionCode> permissions;
  final PermissionSyncStatus status;
  final DateTime? lastSyncedAt;
  final bool isFromCache;
  final String? errorMessage;
  final bool sessionExpired;

  bool get isAuthenticated => userId != null && userId!.isNotEmpty;
  bool get isLoading => status == PermissionSyncStatus.loading;
  bool get hasNoPermissions =>
      isAuthenticated && !isOwner && permissions.isEmpty;

  bool hasPermission(PermissionCode code) {
    if (!isAuthenticated) return false;
    if (isOwner) return true;
    return permissions.contains(code);
  }

  bool hasAnyPermission(Iterable<PermissionCode> codes) {
    if (!isAuthenticated) return false;
    if (isOwner) return true;
    return codes.any(permissions.contains);
  }

  // Navigation section gates (strictly one permission per section).
  bool get canAccessPos => hasPermission(PermissionCode.processPosSales);
  bool get canAccessProducts => hasPermission(PermissionCode.viewProducts);
  bool get canAccessInventory => hasPermission(PermissionCode.viewInventory);
  bool get canAccessReports =>
      hasPermission(PermissionCode.viewDashboardReports);
  bool get canAccessExpenses =>
      hasPermission(PermissionCode.viewRecordExpenses);

  // In-screen action gates.
  bool get canApplyDiscount => hasPermission(PermissionCode.applyDiscount);
  bool get canVoidRefundSale => hasPermission(PermissionCode.voidRefundSale);
  bool get canManageProducts =>
      hasPermission(PermissionCode.manageProductsPrices);
  bool get canAdjustStock => hasPermission(PermissionCode.adjustStock);
  bool get canReceivePurchases =>
      hasPermission(PermissionCode.receivePurchases);

  // Owner-only backend actions.
  bool get canManageExpenseCategories => isOwner;
  bool get canGenerateReports => isOwner;

  /// Returns true if the permission set differs from [other].
  bool hasSamePermissionsAs(PermissionState other) {
    if (userId != other.userId || isOwner != other.isOwner) return false;
    if (permissions.length != other.permissions.length) return false;
    return permissions.containsAll(other.permissions);
  }

  PermissionState copyWith({
    String? userId,
    bool? isOwner,
    Set<PermissionCode>? permissions,
    PermissionSyncStatus? status,
    DateTime? lastSyncedAt,
    bool? isFromCache,
    String? errorMessage,
    bool clearError = false,
    bool? sessionExpired,
  }) {
    return PermissionState(
      userId: userId ?? this.userId,
      isOwner: isOwner ?? this.isOwner,
      permissions: permissions ?? this.permissions,
      status: status ?? this.status,
      lastSyncedAt: lastSyncedAt ?? this.lastSyncedAt,
      isFromCache: isFromCache ?? this.isFromCache,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
      sessionExpired: sessionExpired ?? this.sessionExpired,
    );
  }
}

/// Centralized permission synchronization controller.
///
/// - Scopes cached permissions in Drift strictly by `userId`.
/// - Refreshes from `GET /api/v1/me` on login/start/resume/manual refresh.
/// - Throttles automatic refreshes to avoid excessive network traffic.
/// - Falls back to last synced Drift permissions when offline.
///
/// Security note: Offline cached permissions are for controlled offline UX
/// only. A revoked permission cannot take effect on an offline device until
/// it reconnects and re-syncs. The backend always enforces authorization.
class PermissionController extends Notifier<PermissionState> {
  static const Duration autoRefreshCooldown = Duration(seconds: 15);

  DateTime? _lastFetchAttempt;
  bool _inFlight = false;
  String? _activeUserId;

  @override
  PermissionState build() {
    final session = ref.watch(authControllerProvider).value;
    if (session == null) {
      _activeUserId = null;
      _lastFetchAttempt = null;
      _inFlight = false;
      return const PermissionState.empty();
    }

    final user = session.user;
    final userChanged = _activeUserId != user.id;
    _activeUserId = user.id;

    final initialState = PermissionState(
      userId: user.id,
      isOwner: user.isOwner,
      permissions: Set.unmodifiable(user.permissions),
      status: PermissionSyncStatus.loaded,
      isFromCache: false,
    );

    if (userChanged) {
      _lastFetchAttempt = null;
      // Persist the authenticated user's session permissions into Drift and
      // schedule a non-blocking refresh so web dashboard changes appear right
      // away.
      unawaited(_bootstrapForUser(user));
    }

    return initialState;
  }

  Future<void> _bootstrapForUser(AppUser user) async {
    final cache = ref.read(permissionCacheStoreProvider);
    final cached = await cache.load(user.id);
    if (_activeUserId != user.id) return;

    if (cached != null) {
      // Seed lastSyncedAt from cache without overwriting fresher session data.
      state = state.copyWith(lastSyncedAt: cached.syncedAt);
    }

    await cache.save(userId: user.id, permissions: user.permissions);
    await refresh(force: false);
  }

  /// Synchronizes the current user's permissions from `GET /api/v1/me`.
  ///
  /// When [force] is false, skips the request if a sync was attempted within
  /// [autoRefreshCooldown].
  Future<void> refresh({bool force = false}) async {
    final session = ref.read(authControllerProvider).value;
    if (session == null || _inFlight) return;

    final userId = session.user.id;
    final now = DateTime.now().toUtc();
    if (!force &&
        _lastFetchAttempt != null &&
        now.difference(_lastFetchAttempt!) < autoRefreshCooldown) {
      return;
    }

    _inFlight = true;
    _lastFetchAttempt = now;
    state = state.copyWith(
      status: PermissionSyncStatus.loading,
      clearError: true,
      sessionExpired: false,
    );

    try {
      final freshUser = await ref.read(authRepositoryProvider).me();
      if (_activeUserId != userId || freshUser.id != userId) {
        return;
      }

      final syncedAt = DateTime.now().toUtc();
      await ref
          .read(permissionCacheStoreProvider)
          .save(
            userId: freshUser.id,
            permissions: freshUser.permissions,
            syncedAt: syncedAt,
          );

      // Update the persisted AuthSession so subsequent offline boots use the
      // latest permissions as well.
      await ref.read(authControllerProvider.notifier).updateUser(freshUser);

      state = PermissionState(
        userId: freshUser.id,
        isOwner: freshUser.isOwner,
        permissions: Set.unmodifiable(freshUser.permissions),
        status: PermissionSyncStatus.loaded,
        lastSyncedAt: syncedAt,
        isFromCache: false,
      );
    } on ApiException catch (error) {
      if (_activeUserId != userId) return;
      if (error.isUnauthorized) {
        state = state.copyWith(
          status: PermissionSyncStatus.error,
          errorMessage: error.message,
          sessionExpired: true,
        );
        return;
      }
      await _fallbackToCache(userId, error.message);
    } catch (_) {
      if (_activeUserId != userId) return;
      await _fallbackToCache(
        userId,
        'Could not refresh permissions. Showing last synced permissions.',
      );
    } finally {
      _inFlight = false;
    }
  }

  Future<void> _fallbackToCache(String userId, String message) async {
    final cached = await ref.read(permissionCacheStoreProvider).load(userId);
    if (_activeUserId != userId) return;
    if (cached != null) {
      state = PermissionState(
        userId: userId,
        isOwner: state.isOwner,
        permissions: cached.permissions,
        status: PermissionSyncStatus.error,
        lastSyncedAt: cached.syncedAt,
        isFromCache: true,
        errorMessage: message,
      );
      return;
    }
    state = state.copyWith(
      status: PermissionSyncStatus.error,
      isFromCache: true,
      errorMessage: message,
    );
  }
}

final permissionControllerProvider =
    NotifierProvider<PermissionController, PermissionState>(
      PermissionController.new,
    );
