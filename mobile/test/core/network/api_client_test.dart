import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/config/app_config.dart';
import 'package:smart_retail_pos/core/network/api_client.dart';
import 'package:smart_retail_pos/core/network/api_endpoints.dart';
import 'package:smart_retail_pos/core/network/api_exception.dart';

import '../../support/fake_http_adapter.dart';

Dio _buildDio(AppConfig config, FakeHttpClientAdapter adapter) {
  final dio = Dio(
    BaseOptions(
      baseUrl: config.apiBaseUrl,
      headers: const <String, String>{'Accept': 'application/json'},
      contentType: Headers.jsonContentType,
    ),
  );
  dio.httpClientAdapter = adapter;
  return dio;
}

DioApiClient _buildClient(
  AppConfig config,
  FakeHttpClientAdapter adapter, {
  Future<String?> Function()? accessTokenProvider,
  Future<bool> Function()? refreshSession,
  Future<void> Function()? onUnauthorized,
}) {
  return DioApiClient(
    config: config,
    accessTokenProvider: accessTokenProvider ?? () async => null,
    refreshSession: refreshSession ?? () async => false,
    onUnauthorized: onUnauthorized ?? () async {},
    dio: _buildDio(config, adapter),
    retryDio: _buildDio(config, adapter),
  );
}

void main() {
  late AppConfig config;

  setUp(() {
    config = AppConfig.fromValues(apiBaseUrl: 'http://test.local/api/v1');
  });

  group('DioApiClient', () {
    test(
      'attaches the bearer token and a correlation ID to requests',
      () async {
        final adapter = FakeHttpClientAdapter(
          (options, body) async => jsonBody(<String, dynamic>{'ok': true}),
        );
        final client = _buildClient(
          config,
          adapter,
          accessTokenProvider: () async => 'token-abc',
        );

        final result = await client.get<Map<String, dynamic>>('/me');

        expect(result, <String, dynamic>{'ok': true});
        final request = adapter.requests.single;
        expect(request.headers['Authorization'], 'Bearer token-abc');
        expect(
          request.headers['X-Correlation-ID'],
          matches(
            RegExp(
              r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
            ),
          ),
        );
      },
    );

    test('omits the bearer token on public auth endpoints', () async {
      final adapter = FakeHttpClientAdapter(
        (options, body) async =>
            jsonBody(<String, dynamic>{'access_token': 'x'}),
      );
      final client = _buildClient(
        config,
        adapter,
        accessTokenProvider: () async => 'stale-token',
      );

      await client.post<Map<String, dynamic>>(
        ApiEndpoints.authLogin,
        data: <String, dynamic>{'identifier': 'asha', 'password': 'secret'},
      );

      final request = adapter.requests.single;
      expect(request.headers['Authorization'], isNull);
      expect(request.headers['X-Correlation-ID'], isNotNull);
      final body =
          jsonDecode(adapter.requestBodies.single!) as Map<String, dynamic>;
      expect(body['identifier'], 'asha');
    });

    test('sends query parameters and data for every HTTP verb', () async {
      final adapter = FakeHttpClientAdapter(
        (options, body) async => jsonBody(<String, dynamic>{
          'method': options.method,
          'query': options.queryParameters['q'],
        }),
      );
      final client = _buildClient(config, adapter);

      final get = await client.get<Map<String, dynamic>>(
        '/products',
        queryParameters: <String, dynamic>{'q': 'sugar'},
      );
      final post = await client.post<Map<String, dynamic>>(
        '/sales',
        data: <String, dynamic>{'a': 1},
      );
      final put = await client.put<Map<String, dynamic>>(
        '/settings',
        data: <String, dynamic>{'b': 2},
      );
      final patch = await client.patch<Map<String, dynamic>>(
        '/settings',
        data: <String, dynamic>{'c': 3},
      );
      final delete = await client.delete<Map<String, dynamic>>(
        '/settings',
        data: <String, dynamic>{'d': 4},
      );

      expect(get, <String, dynamic>{'method': 'GET', 'query': 'sugar'});
      expect(post['method'], 'POST');
      expect(put['method'], 'PUT');
      expect(patch['method'], 'PATCH');
      expect(delete['method'], 'DELETE');
      expect(adapter.requests.map((request) => request.method), <String>[
        'GET',
        'POST',
        'PUT',
        'PATCH',
        'DELETE',
      ]);
      expect(adapter.requestBodies[0], isNull);
      expect(jsonDecode(adapter.requestBodies[1]!), <String, dynamic>{'a': 1});
    });

    test(
      'refreshes once on an expired-token 401 and retries the request',
      () async {
        var token = 'expired-token';
        var refreshCalls = 0;
        var unauthorizedCalls = 0;
        final adapter = FakeHttpClientAdapter((options, body) async {
          if (options.headers['Authorization'] == 'Bearer fresh-token') {
            return jsonBody(<String, dynamic>{'id': 'user-1'});
          }
          return errorBody(
            statusCode: 401,
            code: ApiErrorCode.unauthorized,
            message: 'Access token expired.',
          );
        });
        final client = _buildClient(
          config,
          adapter,
          accessTokenProvider: () async => token,
          refreshSession: () async {
            refreshCalls += 1;
            token = 'fresh-token';
            return true;
          },
          onUnauthorized: () async {
            unauthorizedCalls += 1;
          },
        );

        final result = await client.get<Map<String, dynamic>>('/me');

        expect(result, <String, dynamic>{'id': 'user-1'});
        expect(refreshCalls, 1);
        expect(unauthorizedCalls, 0);
        expect(adapter.requests, hasLength(2));
        expect(adapter.authorizationHeaders, <String>[
          'Bearer expired-token',
          'Bearer fresh-token',
        ]);
      },
    );

    test('signs the user out when token refresh fails', () async {
      var refreshCalls = 0;
      var unauthorizedCalls = 0;
      final adapter = FakeHttpClientAdapter(
        (options, body) async => errorBody(
          statusCode: 401,
          code: ApiErrorCode.unauthorized,
          message: 'Access token expired.',
        ),
      );
      final client = _buildClient(
        config,
        adapter,
        accessTokenProvider: () async => 'expired-token',
        refreshSession: () async {
          refreshCalls += 1;
          return false;
        },
        onUnauthorized: () async {
          unauthorizedCalls += 1;
        },
      );

      await expectLater(
        client.get<Map<String, dynamic>>('/me'),
        throwsA(
          isA<ApiException>()
              .having((error) => error.code, 'code', ApiErrorCode.unauthorized)
              .having((error) => error.statusCode, 'statusCode', 401),
        ),
      );
      expect(refreshCalls, 1);
      expect(unauthorizedCalls, 1);
      expect(adapter.requests, hasLength(1));
    });

    test(
      'does not loop when the retried request is still unauthorized',
      () async {
        var refreshCalls = 0;
        var unauthorizedCalls = 0;
        final adapter = FakeHttpClientAdapter(
          (options, body) async => errorBody(
            statusCode: 401,
            code: ApiErrorCode.unauthorized,
            message: 'Access token rejected.',
          ),
        );
        final client = _buildClient(
          config,
          adapter,
          accessTokenProvider: () async => 'token',
          refreshSession: () async {
            refreshCalls += 1;
            return true;
          },
          onUnauthorized: () async {
            unauthorizedCalls += 1;
          },
        );

        await expectLater(
          client.get<Map<String, dynamic>>('/me'),
          throwsA(isA<ApiException>()),
        );
        expect(refreshCalls, 1);
        expect(unauthorizedCalls, 1);
        expect(adapter.requests, hasLength(2));
      },
    );

    test('does not refresh or sign out for business 401 errors', () async {
      var refreshCalls = 0;
      var unauthorizedCalls = 0;
      final adapter = FakeHttpClientAdapter(
        (options, body) async => errorBody(
          statusCode: 401,
          code: ApiErrorCode.passwordChangeRequired,
          message: 'Change your temporary password first.',
          correlationId: 'corr-9',
        ),
      );
      final client = _buildClient(
        config,
        adapter,
        accessTokenProvider: () async => 'token',
        refreshSession: () async {
          refreshCalls += 1;
          return true;
        },
        onUnauthorized: () async {
          unauthorizedCalls += 1;
        },
      );

      await expectLater(
        client.get<Map<String, dynamic>>('/sales'),
        throwsA(
          isA<ApiException>()
              .having(
                (error) => error.code,
                'code',
                ApiErrorCode.passwordChangeRequired,
              )
              .having((error) => error.requiresPasswordChange, 'flag', isTrue)
              .having(
                (error) => error.correlationId,
                'correlationId',
                'corr-9',
              ),
        ),
      );
      expect(refreshCalls, 0);
      expect(unauthorizedCalls, 0);
      expect(adapter.requests, hasLength(1));
    });

    test('maps backend error envelopes to ApiException', () async {
      final adapter = FakeHttpClientAdapter(
        (options, body) async => errorBody(
          statusCode: 409,
          code: ApiErrorCode.syncConflict,
          message: 'Sale conflicts with server stock.',
          details: <String, dynamic>{'client_transaction_id': 'txn-1'},
        ),
      );
      final client = _buildClient(config, adapter);

      await expectLater(
        client.post<Map<String, dynamic>>(ApiEndpoints.syncSales),
        throwsA(
          isA<ApiException>()
              .having((error) => error.code, 'code', ApiErrorCode.syncConflict)
              .having((error) => error.statusCode, 'statusCode', 409)
              .having((error) => error.details, 'details', <String, dynamic>{
                'client_transaction_id': 'txn-1',
              }),
        ),
      );
    });

    test('maps transport failures to ApiException', () async {
      final adapter = FakeHttpClientAdapter((options, body) async {
        throw DioException(
          requestOptions: options,
          type: DioExceptionType.connectionTimeout,
        );
      });
      final client = _buildClient(config, adapter);

      await expectLater(
        client.get<Map<String, dynamic>>('/me'),
        throwsA(
          isA<ApiException>().having(
            (error) => error.code,
            'code',
            ApiErrorCode.timeout,
          ),
        ),
      );
    });
  });
}
