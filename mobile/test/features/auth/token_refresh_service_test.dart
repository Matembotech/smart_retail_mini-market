import 'dart:async';
import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/config/app_config.dart';
import 'package:smart_retail_pos/core/network/api_endpoints.dart';
import 'package:smart_retail_pos/core/storage/device_id_service.dart';
import 'package:smart_retail_pos/features/auth/data/auth_session_store.dart';
import 'package:smart_retail_pos/features/auth/data/token_refresh_service.dart';

import '../../support/auth_fixtures.dart';
import '../../support/fake_http_adapter.dart';
import '../../support/fake_key_value_store.dart';

void main() {
  group('TokenRefreshService', () {
    late FakeKeyValueStore storage;
    late AuthSessionStore store;
    late AppConfig config;

    setUp(() {
      storage = FakeKeyValueStore();
      store = AuthSessionStore(storage);
      config = AppConfig.fromValues(apiBaseUrl: 'http://test.local/api/v1');
    });

    TokenRefreshService buildService(FakeHttpClientAdapter adapter) {
      final dio = Dio(BaseOptions(baseUrl: config.apiBaseUrl))
        ..httpClientAdapter = adapter;
      return TokenRefreshService(
        config: config,
        store: store,
        deviceIdService: DeviceIdService(storage),
        dio: dio,
      );
    }

    test(
      'returns false without calling the API when no session exists',
      () async {
        final adapter = FakeHttpClientAdapter(
          (_, _) async => jsonBody(<String, dynamic>{}),
        );
        final service = buildService(adapter);

        expect(await service.refresh(), isFalse);
        expect(adapter.requests, isEmpty);
      },
    );

    test(
      'rotates tokens, persists the refreshed session and sends device info',
      () async {
        await store.save(sampleSession());
        final deviceId = await DeviceIdService(storage).getOrCreate();
        final adapter = FakeHttpClientAdapter((options, body) async {
          expect(options.path, ApiEndpoints.authRefresh);
          final decoded = jsonDecode(body!) as Map<String, dynamic>;
          expect(decoded['refresh_token'], 'refresh-token-1');
          expect(decoded['device_info'], 'smart-retail-pos:$deviceId');
          return jsonBody(
            sampleSessionJson(
              accessToken: 'access-token-2',
              refreshToken: 'refresh-token-2',
            ),
          );
        });
        final service = buildService(adapter);

        expect(await service.refresh(), isTrue);
        expect(adapter.requests, hasLength(1));
        expect(store.session?.accessToken, 'access-token-2');
        expect(store.session?.refreshToken, 'refresh-token-2');
        final reloaded = await AuthSessionStore(storage).load();
        expect(reloaded?.accessToken, 'access-token-2');
      },
    );

    test(
      'shares a single in-flight refresh across concurrent callers',
      () async {
        await store.save(sampleSession());
        final gate = Completer<void>();
        final adapter = FakeHttpClientAdapter((_, _) async {
          await gate.future;
          return jsonBody(
            sampleSessionJson(
              accessToken: 'access-token-2',
              refreshToken: 'refresh-token-2',
            ),
          );
        });
        final service = buildService(adapter);

        final first = service.refresh();
        final second = service.refresh();
        gate.complete();
        final results = await Future.wait(<Future<bool>>[first, second]);

        expect(results, <bool>[true, true]);
        expect(adapter.requests, hasLength(1));
        expect(store.session?.accessToken, 'access-token-2');
      },
    );

    test('keeps the existing session when refresh fails', () async {
      await store.save(sampleSession());
      final adapter = FakeHttpClientAdapter(
        (_, _) async => errorBody(
          statusCode: 401,
          code: 'UNAUTHORIZED',
          message: 'Refresh token expired.',
        ),
      );
      final service = buildService(adapter);

      expect(await service.refresh(), isFalse);
      expect(store.session?.accessToken, 'access-token-1');
      expect(store.session?.refreshToken, 'refresh-token-1');
    });
  });
}
