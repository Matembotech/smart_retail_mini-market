import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/network/api_endpoints.dart';
import 'package:smart_retail_pos/core/network/api_exception.dart';
import 'package:smart_retail_pos/core/storage/device_id_service.dart';
import 'package:smart_retail_pos/core/storage/key_value_store.dart';
import 'package:smart_retail_pos/features/auth/application/auth_providers.dart';
import 'package:smart_retail_pos/features/auth/data/auth_session_store.dart';
import 'package:smart_retail_pos/features/auth/domain/auth_models.dart';

import '../../support/auth_fixtures.dart';
import '../../support/fake_api_client.dart';
import '../../support/fake_key_value_store.dart';

ProviderContainer _buildContainer(FakeKeyValueStore store, FakeApiClient api) {
  final container = ProviderContainer(
    overrides: [
      keyValueStoreProvider.overrideWith((ref) => store),
      apiClientProvider.overrideWith((ref) => api),
    ],
  );
  addTearDown(container.dispose);
  return container;
}

void main() {
  group('AuthController', () {
    late FakeKeyValueStore store;
    late FakeApiClient api;

    setUp(() {
      store = FakeKeyValueStore();
      api = FakeApiClient();
    });

    test('starts without a session when storage is empty', () async {
      final container = _buildContainer(store, api);

      final session = await container.read(authControllerProvider.future);

      expect(session, isNull);
      expect(container.read(authControllerProvider).hasValue, isTrue);
    });

    test(
      'restores a persisted session offline without network calls',
      () async {
        await store.write(
          AuthSessionStore.storageKey,
          jsonEncode(sampleSessionJson().cast<String, Object?>()),
        );
        final container = _buildContainer(store, api);

        final session = await container.read(authControllerProvider.future);

        expect(session?.accessToken, 'access-token-1');
        expect(session?.user.fullName, 'Asha Juma');
        expect(api.requests, isEmpty);
      },
    );

    test(
      'login sends device info, persists the session and updates state',
      () async {
        api.stub('POST', ApiEndpoints.authLogin, (request) async {
          final body = request.data! as Map<String, dynamic>;
          expect(body['identifier'], 'asha');
          expect(body['password'], 'TempPass123!@#');
          expect(body['device_info'], startsWith('smart-retail-pos:'));
          return sampleSessionJson();
        });
        final container = _buildContainer(store, api);
        await container.read(authControllerProvider.future);

        await container
            .read(authControllerProvider.notifier)
            .login(identifier: '  asha  ', password: 'TempPass123!@#');

        final state = container.read(authControllerProvider).value;
        expect(state?.accessToken, 'access-token-1');
        expect(state?.user.username, 'asha');

        final saved = await container.read(authSessionStoreProvider).load();
        expect(saved?.refreshToken, 'refresh-token-1');

        final deviceId = await container
            .read(deviceIdServiceProvider)
            .getOrCreate();
        expect(store.values[DeviceIdService.storageKey], deviceId);
        expect(api.calls('POST', ApiEndpoints.authLogin), 1);
      },
    );

    test('login failure propagates the error and keeps prior state', () async {
      api.stub(
        'POST',
        ApiEndpoints.authLogin,
        (_) async => throw const ApiException(
          code: ApiErrorCode.unauthorized,
          message: 'Invalid username or password.',
          statusCode: 401,
        ),
      );
      final container = _buildContainer(store, api);
      await container.read(authControllerProvider.future);

      await expectLater(
        container
            .read(authControllerProvider.notifier)
            .login(identifier: 'asha', password: 'wrong'),
        throwsA(
          isA<ApiException>().having(
            (error) => error.message,
            'message',
            'Invalid username or password.',
          ),
        ),
      );

      expect(container.read(authControllerProvider).value, isNull);
      expect(store.values.containsKey(AuthSessionStore.storageKey), isFalse);
    });

    test(
      'changePassword persists the new session and clears the flag',
      () async {
        await store.write(
          AuthSessionStore.storageKey,
          jsonEncode(
            sampleSessionJson(user: sampleUserJson(mustChangePassword: true))
                .cast<String, Object?>(),
          ),
        );
        api.stub('POST', ApiEndpoints.authChangePassword, (request) async {
          final body = request.data! as Map<String, dynamic>;
          expect(body['current_password'], 'TempPass123!@#');
          expect(body['new_password'], 'StrongNewPass123!');
          expect(body['device_info'], startsWith('smart-retail-pos:'));
          return sampleSessionJson(
            accessToken: 'access-token-2',
            refreshToken: 'refresh-token-2',
          );
        });
        final container = _buildContainer(store, api);
        final restored = await container.read(authControllerProvider.future);
        expect(restored?.mustChangePassword, isTrue);

        await container
            .read(authControllerProvider.notifier)
            .changePassword(
              currentPassword: 'TempPass123!@#',
              newPassword: 'StrongNewPass123!',
            );

        final state = container.read(authControllerProvider).value;
        expect(state?.mustChangePassword, isFalse);
        expect(state?.accessToken, 'access-token-2');
        final saved = await container.read(authSessionStoreProvider).load();
        expect(saved?.refreshToken, 'refresh-token-2');
      },
    );

    test('refreshProfile updates the cached user when online', () async {
      await store.write(
        AuthSessionStore.storageKey,
        jsonEncode(sampleSessionJson().cast<String, Object?>()),
      );
      api.stubValue(
        'GET',
        ApiEndpoints.me,
        sampleUserJson(
          fullName: 'Asha Juma Updated',
          permissions: const <String>['view_products', 'view_inventory'],
        ),
      );
      final container = _buildContainer(store, api);
      await container.read(authControllerProvider.future);

      await container.read(authControllerProvider.notifier).refreshProfile();

      final state = container.read(authControllerProvider).value;
      expect(state?.user.fullName, 'Asha Juma Updated');
      expect(state?.user.permissions, <PermissionCode>[
        PermissionCode.viewProducts,
        PermissionCode.viewInventory,
      ]);
      expect(state?.accessToken, 'access-token-1');
      final saved = await container.read(authSessionStoreProvider).load();
      expect(saved?.user.fullName, 'Asha Juma Updated');
    });

    test('refreshProfile keeps the cached user when offline', () async {
      await store.write(
        AuthSessionStore.storageKey,
        jsonEncode(sampleSessionJson().cast<String, Object?>()),
      );
      api.stub(
        'GET',
        ApiEndpoints.me,
        (_) async => throw const ApiException(
          code: ApiErrorCode.networkError,
          message: 'Offline',
        ),
      );
      final container = _buildContainer(store, api);
      await container.read(authControllerProvider.future);

      await container.read(authControllerProvider.notifier).refreshProfile();

      final state = container.read(authControllerProvider).value;
      expect(state?.user.fullName, 'Asha Juma');
      expect(state?.accessToken, 'access-token-1');
    });

    test('reauthenticate returns the short-lived reauth token', () async {
      api.stubValue('POST', ApiEndpoints.authReauthenticate, <String, dynamic>{
        'reauth_token': 'reauth-token-123',
        'expires_in': 300,
      });
      final container = _buildContainer(store, api);
      await container.read(authControllerProvider.future);

      final token = await container
          .read(authControllerProvider.notifier)
          .reauthenticate('StrongNewPass123!');

      expect(token, 'reauth-token-123');
      final body = api.requests.single.data! as Map<String, dynamic>;
      expect(body['password'], 'StrongNewPass123!');
    });

    test('logout revokes the refresh token and clears local storage', () async {
      await store.write(
        AuthSessionStore.storageKey,
        jsonEncode(sampleSessionJson().cast<String, Object?>()),
      );
      api.stubValue('POST', ApiEndpoints.authLogout, <String, dynamic>{
        'message': 'Signed out.',
      });
      final container = _buildContainer(store, api);
      await container.read(authControllerProvider.future);

      await container.read(authControllerProvider.notifier).logout();

      expect(container.read(authControllerProvider).value, isNull);
      expect(store.values.containsKey(AuthSessionStore.storageKey), isFalse);
      final body = api.requests.single.data! as Map<String, dynamic>;
      expect(body['refresh_token'], 'refresh-token-1');
      expect(body['all_sessions'], isFalse);
    });

    test(
      'logout clears local state even when the server is unreachable',
      () async {
        await store.write(
          AuthSessionStore.storageKey,
          jsonEncode(sampleSessionJson().cast<String, Object?>()),
        );
        api.stub(
          'POST',
          ApiEndpoints.authLogout,
          (_) async => throw const ApiException(
            code: ApiErrorCode.networkError,
            message: 'Offline',
          ),
        );
        final container = _buildContainer(store, api);
        await container.read(authControllerProvider.future);

        await container.read(authControllerProvider.notifier).logout();

        expect(container.read(authControllerProvider).value, isNull);
        expect(store.values.containsKey(AuthSessionStore.storageKey), isFalse);
      },
    );
  });
}
