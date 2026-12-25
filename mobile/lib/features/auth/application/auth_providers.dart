import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/app_config.dart';
import '../../../core/network/api_client.dart';
import '../../../core/storage/device_id_service.dart';
import '../../../core/storage/key_value_store.dart';
import '../data/auth_repository.dart';
import '../data/auth_session_store.dart';
import '../data/permission_cache_store.dart';
import '../data/token_refresh_service.dart';
import '../domain/auth_models.dart';

final authSessionStoreProvider = Provider<AuthSessionStore>(
  (ref) => AuthSessionStore(ref.watch(keyValueStoreProvider)),
);

final tokenRefreshServiceProvider = Provider<TokenRefreshService>((ref) {
  return TokenRefreshService(
    config: ref.watch(appConfigProvider),
    store: ref.watch(authSessionStoreProvider),
    deviceIdService: ref.watch(deviceIdServiceProvider),
  );
});

final apiClientProvider = Provider<ApiClient>((ref) {
  final store = ref.watch(authSessionStoreProvider);
  final refreshService = ref.watch(tokenRefreshServiceProvider);
  return DioApiClient(
    config: ref.watch(appConfigProvider),
    accessTokenProvider: () async => store.session?.accessToken,
    refreshSession: refreshService.refresh,
    onUnauthorized: () async {
      await store.clear();
      ref.invalidate(authControllerProvider);
    },
  );
});

final authRepositoryProvider = Provider<AuthRepository>(
  (ref) => AuthRepository(ref.watch(apiClientProvider)),
);

/// Owns the active session lifecycle: restore, login, password change, logout.
class AuthController extends AsyncNotifier<AuthSession?> {
  @override
  Future<AuthSession?> build() async {
    try {
      return await ref.read(authSessionStoreProvider).load();
    } catch (_) {
      return null;
    }
  }

  Future<void> login({
    required String identifier,
    required String password,
  }) async {
    final deviceInfo = await ref
        .read(deviceIdServiceProvider)
        .deviceInfoLabel();
    final session = await ref
        .read(authRepositoryProvider)
        .login(
          identifier: identifier,
          password: password,
          deviceInfo: deviceInfo,
        );
    await ref.read(authSessionStoreProvider).save(session);
    // Cache permissions scoped strictly to this user ID immediately on login.
    await ref
        .read(permissionCacheStoreProvider)
        .save(userId: session.user.id, permissions: session.user.permissions);
    state = AsyncData(session);
  }

  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    final deviceInfo = await ref
        .read(deviceIdServiceProvider)
        .deviceInfoLabel();
    final session = await ref
        .read(authRepositoryProvider)
        .changePassword(
          currentPassword: currentPassword,
          newPassword: newPassword,
          deviceInfo: deviceInfo,
        );
    await ref.read(authSessionStoreProvider).save(session);
    // Cache permissions scoped strictly to this user ID immediately on login.
    await ref
        .read(permissionCacheStoreProvider)
        .save(userId: session.user.id, permissions: session.user.permissions);
    state = AsyncData(session);
  }

  /// Updates the cached user profile without replacing tokens.
  Future<void> updateUser(AppUser user) async {
    final current = state.value ?? ref.read(authSessionStoreProvider).session;
    if (current == null || current.user.id != user.id) return;
    final updated = current.copyWith(user: user);
    await ref.read(authSessionStoreProvider).save(updated);
    state = AsyncData(updated);
  }

  /// Refreshes the cached user profile. Offline failures keep the cached user.
  Future<void> refreshProfile() async {
    final current = state.value;
    if (current == null) return;
    try {
      final user = await ref.read(authRepositoryProvider).me();
      final updated = current.copyWith(user: user);
      await ref.read(authSessionStoreProvider).save(updated);
      state = AsyncData(updated);
    } catch (_) {
      // Keep the cached profile when the network is unavailable.
    }
  }

  Future<String> reauthenticate(String password) {
    return ref.read(authRepositoryProvider).reauthenticate(password: password);
  }

  Future<void> logout() async {
    final current = state.value ?? ref.read(authSessionStoreProvider).session;
    if (current != null) {
      try {
        await ref
            .read(authRepositoryProvider)
            .logout(refreshToken: current.refreshToken);
      } catch (_) {
        // Local sign-out must succeed even when the server is unreachable.
      }
    }
    await ref.read(authSessionStoreProvider).clear();
    // Clear cached permissions on logout so another employee logging in on the
    // same device can never inherit the previous employee's permissions.
    await ref.read(permissionCacheStoreProvider).clearAll();
    state = const AsyncData(null);
  }
}

final authControllerProvider =
    AsyncNotifierProvider<AuthController, AuthSession?>(AuthController.new);
