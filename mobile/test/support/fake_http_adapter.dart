import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';

typedef FakeAdapterHandler = Future<ResponseBody> Function(
  RequestOptions options,
  String? body,
);

/// Minimal Dio [HttpClientAdapter] used to exercise interceptors and error
/// mapping without a network connection.
class FakeHttpClientAdapter implements HttpClientAdapter {
  FakeHttpClientAdapter(this.handler);

  final FakeAdapterHandler handler;
  final List<RequestOptions> requests = <RequestOptions>[];
  final List<String?> requestBodies = <String?>[];

  /// Authorization header observed on each request, captured at fetch time.
  ///
  /// Dio reuses the same [RequestOptions] instance when a request is retried,
  /// so [requests] reflects later mutations (for example a refreshed bearer
  /// token). This list preserves what was actually sent on the wire.
  final List<String?> authorizationHeaders = <String?>[];

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    requests.add(options);
    authorizationHeaders.add(options.headers['Authorization'] as String?);
    String? body;
    if (requestStream != null) {
      final builder = BytesBuilder(copy: false);
      await for (final chunk in requestStream) {
        builder.add(chunk);
      }
      final bytes = builder.takeBytes();
      if (bytes.isNotEmpty) body = utf8.decode(bytes);
    }
    requestBodies.add(body);
    return handler(options, body);
  }

  @override
  void close({bool force = false}) {}
}

ResponseBody jsonBody(Object? body, {int statusCode = 200}) {
  return ResponseBody.fromString(
    jsonEncode(body),
    statusCode,
    headers: <String, List<String>>{
      Headers.contentTypeHeader: <String>[Headers.jsonContentType],
    },
  );
}

ResponseBody errorBody({
  required int statusCode,
  required String code,
  required String message,
  String? correlationId,
  Map<String, dynamic>? details,
}) {
  return jsonBody(<String, dynamic>{
    'error': <String, dynamic>{
      'code': code,
      'message': message,
      'correlation_id': ?correlationId,
      'details': ?details,
    },
  }, statusCode: statusCode);
}
