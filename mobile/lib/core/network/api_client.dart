import 'package:dio/dio.dart';
import 'package:uuid/uuid.dart';

import '../config/app_config.dart';
import 'api_endpoints.dart';
import 'api_exception.dart';

typedef AccessTokenProvider = Future<String?> Function();
typedef SessionRefreshCallback = Future<bool> Function();
typedef UnauthorizedCallback = Future<void> Function();

/// Thin HTTP contract used by repositories and faked in tests.
abstract interface class ApiClient {
  Future<T> get<T>(
    String path, {
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  });
  Future<T> post<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  });
  Future<T> put<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  });
  Future<T> patch<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  });
  Future<T> delete<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  });
}

/// Dio-backed client that injects auth tokens, retries once after a token
/// refresh on 401, attaches correlation IDs and maps failures to [ApiException].
class DioApiClient implements ApiClient {
  DioApiClient({
    required AppConfig config,
    required this._accessTokenProvider,
    required this._refreshSession,
    required this._onUnauthorized,
    Dio? dio,
    Dio? retryDio,
  }) : _dio = dio ?? Dio(_baseOptions(config)),
       _retryDio = retryDio ?? Dio(_baseOptions(config)) {
    _dio.interceptors.add(
      QueuedInterceptorsWrapper(
        onRequest: (options, handler) async {
          options.headers.putIfAbsent('X-Correlation-ID', () => _uuid.v4());
          final path = options.path;
          final isPublicAuthCall =
              path == ApiEndpoints.authLogin ||
              path == ApiEndpoints.authRefresh ||
              path == ApiEndpoints.authRegister ||
              path == ApiEndpoints.authBootstrapOwner;
          if (!isPublicAuthCall) {
            final token = await _accessTokenProvider();
            if (token != null && token.isNotEmpty) {
              options.headers['Authorization'] = 'Bearer $token';
            }
          }
          handler.next(options);
        },
        onError: (error, handler) async {
          final statusCode = error.response?.statusCode;
          final path = error.requestOptions.path;
          final isRefreshOrLogin =
              path == ApiEndpoints.authLogin ||
              path == ApiEndpoints.authRefresh;
          final alreadyRetried =
              error.requestOptions.extra['_authRetried'] == true;
          // Only expired/invalid access tokens should trigger refresh + logout.
          // Business 401s (password change required, temporary password expired,
          // reauth required) are handled by the UI without dropping the session.
          final errorCode = _extractErrorCode(error.response?.data);
          final isTokenFailure =
              errorCode == null || errorCode == ApiErrorCode.unauthorized;

          if (statusCode == 401 &&
              !isRefreshOrLogin &&
              !alreadyRetried &&
              isTokenFailure) {
            var refreshed = false;
            try {
              refreshed = await _refreshSession();
            } catch (_) {
              refreshed = false;
            }
            if (refreshed) {
              final token = await _accessTokenProvider();
              final requestOptions = error.requestOptions;
              requestOptions.extra['_authRetried'] = true;
              requestOptions.headers.remove('Authorization');
              if (token != null && token.isNotEmpty) {
                requestOptions.headers['Authorization'] = 'Bearer $token';
              }
              try {
                final response = await _retryDio.fetch<dynamic>(requestOptions);
                handler.resolve(response);
                return;
              } on DioException catch (retryError) {
                if (retryError.response?.statusCode == 401) {
                  await _onUnauthorized();
                }
                handler.next(retryError);
                return;
              }
            }
            await _onUnauthorized();
          }
          handler.next(error);
        },
      ),
    );
  }

  static String? _extractErrorCode(Object? data) {
    if (data is Map) {
      final error = data['error'];
      if (error is Map) return error['code']?.toString();
    }
    return null;
  }

  final AccessTokenProvider _accessTokenProvider;
  final SessionRefreshCallback _refreshSession;
  final UnauthorizedCallback _onUnauthorized;
  final Dio _dio;
  final Dio _retryDio;
  final Uuid _uuid = const Uuid();

  static BaseOptions _baseOptions(AppConfig config) {
    return BaseOptions(
      baseUrl: config.apiBaseUrl,
      connectTimeout: config.connectTimeout,
      receiveTimeout: config.receiveTimeout,
      sendTimeout: config.sendTimeout,
      headers: const {'Accept': 'application/json'},
      contentType: Headers.jsonContentType,
    );
  }

  @override
  Future<T> get<T>(
    String path, {
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _request<T>(
      'GET',
      path,
      queryParameters: queryParameters,
      headers: headers,
    );
  }

  @override
  Future<T> post<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _request<T>(
      'POST',
      path,
      data: data,
      queryParameters: queryParameters,
      headers: headers,
    );
  }

  @override
  Future<T> put<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _request<T>(
      'PUT',
      path,
      data: data,
      queryParameters: queryParameters,
      headers: headers,
    );
  }

  @override
  Future<T> patch<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _request<T>(
      'PATCH',
      path,
      data: data,
      queryParameters: queryParameters,
      headers: headers,
    );
  }

  @override
  Future<T> delete<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _request<T>(
      'DELETE',
      path,
      data: data,
      queryParameters: queryParameters,
      headers: headers,
    );
  }

  Future<T> _request<T>(
    String method,
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) async {
    try {
      final response = await _dio.request<T>(
        path,
        data: data,
        queryParameters: queryParameters,
        options: Options(method: method, headers: headers),
      );
      final body = response.data;
      if (body is T) return body;
      if (body == null && null is T) return null as T;
      throw ApiException(
        code: ApiErrorCode.unexpected,
        message: 'Unexpected response format from server.',
        statusCode: response.statusCode,
      );
    } on DioException catch (exception) {
      throw ApiException.fromDioException(exception);
    }
  }
}
