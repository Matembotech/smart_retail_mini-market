import 'package:smart_retail_pos/core/network/api_client.dart';
import 'package:smart_retail_pos/core/network/api_exception.dart';

class FakeApiRequest {
  const FakeApiRequest({
    required this.method,
    required this.path,
    this.data,
    this.queryParameters,
    this.headers,
  });

  final String method;
  final String path;
  final Object? data;
  final Map<String, dynamic>? queryParameters;
  final Map<String, String>? headers;
}

typedef FakeApiHandler = Future<Object?> Function(FakeApiRequest request);

/// Scriptable [ApiClient] double that records requests for assertions.
class FakeApiClient implements ApiClient {
  final List<FakeApiRequest> requests = <FakeApiRequest>[];
  final Map<String, FakeApiHandler> _handlers = <String, FakeApiHandler>{};

  void stub(String method, String path, FakeApiHandler handler) {
    _handlers['${method.toUpperCase()} $path'] = handler;
  }

  void stubValue(String method, String path, Object? value) {
    stub(method, path, (_) async => value);
  }

  int calls(String method, String path) {
    return requests
        .where(
          (request) =>
              request.method == method.toUpperCase() && request.path == path,
        )
        .length;
  }

  @override
  Future<T> get<T>(
    String path, {
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _handle<T>(
      FakeApiRequest(
        method: 'GET',
        path: path,
        queryParameters: queryParameters,
        headers: headers,
      ),
    );
  }

  @override
  Future<T> post<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _handle<T>(
      FakeApiRequest(
        method: 'POST',
        path: path,
        data: data,
        queryParameters: queryParameters,
        headers: headers,
      ),
    );
  }

  @override
  Future<T> put<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _handle<T>(
      FakeApiRequest(
        method: 'PUT',
        path: path,
        data: data,
        queryParameters: queryParameters,
        headers: headers,
      ),
    );
  }

  @override
  Future<T> patch<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _handle<T>(
      FakeApiRequest(
        method: 'PATCH',
        path: path,
        data: data,
        queryParameters: queryParameters,
        headers: headers,
      ),
    );
  }

  @override
  Future<T> delete<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) {
    return _handle<T>(
      FakeApiRequest(
        method: 'DELETE',
        path: path,
        data: data,
        queryParameters: queryParameters,
        headers: headers,
      ),
    );
  }

  Future<T> _handle<T>(FakeApiRequest request) async {
    requests.add(request);
    final handler = _handlers['${request.method} ${request.path}'];
    if (handler == null) {
      throw ApiException(
        code: ApiErrorCode.notFound,
        message: 'No fake handler for ${request.method} ${request.path}.',
      );
    }
    final result = await handler(request);
    if (result is T) return result;
    throw StateError(
      'Fake handler for ${request.method} ${request.path} returned '
      '${result.runtimeType}, expected $T.',
    );
  }
}
