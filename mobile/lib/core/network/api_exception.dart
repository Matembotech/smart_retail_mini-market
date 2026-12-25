import 'package:dio/dio.dart';

/// Error codes emitted by the backend (`{ "error": { "code", "message", ... } }`)
/// plus client-side transport codes.
abstract final class ApiErrorCode {
  static const String validationError = 'VALIDATION_ERROR';
  static const String notFound = 'NOT_FOUND';
  static const String unauthorized = 'UNAUTHORIZED';
  static const String forbidden = 'PERMISSION_DENIED';
  static const String conflict = 'CONFLICT';
  static const String rateLimited = 'RATE_LIMITED';
  static const String reauthRequired = 'REAUTH_REQUIRED';
  static const String passwordChangeRequired = 'PASSWORD_CHANGE_REQUIRED';
  static const String temporaryPasswordExpired = 'TEMPORARY_PASSWORD_EXPIRED';
  static const String accountDisabled = 'ACCOUNT_DISABLED';
  static const String syncConflict = 'SYNC_CONFLICT';
  static const String idempotencyConflict = 'IDEMPOTENCY_CONFLICT';
  static const String insufficientStock = 'INSUFFICIENT_STOCK';
  static const String priceChanged = 'PRICE_CHANGED';
  static const String paymentPending = 'PAYMENT_PENDING';

  // Client-side / transport codes
  static const String networkError = 'NETWORK_ERROR';
  static const String timeout = 'TIMEOUT';
  static const String cancelled = 'REQUEST_CANCELLED';
  static const String unexpected = 'UNEXPECTED_ERROR';
}

/// Typed exception surfaced by the API client for all failures.
class ApiException implements Exception {
  const ApiException({
    required this.code,
    required this.message,
    this.statusCode,
    this.correlationId,
    this.details,
  });

  final String code;
  final String message;
  final int? statusCode;
  final String? correlationId;
  final Map<String, dynamic>? details;

  bool get isUnauthorized =>
      statusCode == 401 || code == ApiErrorCode.unauthorized;
  bool get isForbidden => statusCode == 403 || code == ApiErrorCode.forbidden;
  bool get isNetworkError =>
      code == ApiErrorCode.networkError || code == ApiErrorCode.timeout;
  bool get requiresPasswordChange =>
      code == ApiErrorCode.passwordChangeRequired;
  bool get temporaryPasswordExpired =>
      code == ApiErrorCode.temporaryPasswordExpired;
  bool get requiresReauth => code == ApiErrorCode.reauthRequired;

  factory ApiException.fromDioException(DioException exception) {
    final response = exception.response;
    final statusCode = response?.statusCode;
    final data = response?.data;

    if (data is Map) {
      final error = data['error'];
      if (error is Map) {
        final rawDetails = error['details'];
        return ApiException(
          code: (error['code'] ?? ApiErrorCode.unexpected).toString(),
          message: (error['message'] ?? _fallbackMessage(exception)).toString(),
          statusCode: statusCode,
          correlationId: error['correlation_id']?.toString(),
          details: rawDetails is Map
              ? Map<String, dynamic>.from(rawDetails)
              : null,
        );
      }
    }

    if (data is String &&
        data.trim().isNotEmpty &&
        statusCode != null &&
        statusCode >= 500) {
      // Most proxies return HTML for 5xx errors; keep the message user-friendly.
      return ApiException(
        code: ApiErrorCode.unexpected,
        message: _fallbackMessage(exception),
        statusCode: statusCode,
      );
    }

    return switch (exception.type) {
      DioExceptionType.connectionTimeout ||
      DioExceptionType.sendTimeout ||
      DioExceptionType.receiveTimeout ||
      DioExceptionType.transformTimeout => ApiException(
        code: ApiErrorCode.timeout,
        message: 'The request timed out. Please try again.',
        statusCode: statusCode,
      ),
      DioExceptionType.connectionError ||
      DioExceptionType.unknown => ApiException(
        code: ApiErrorCode.networkError,
        message:
            'Cannot reach the server. Check your connection and try again.',
        statusCode: statusCode,
      ),
      DioExceptionType.cancel => ApiException(
        code: ApiErrorCode.cancelled,
        message: 'The request was cancelled.',
        statusCode: statusCode,
      ),
      DioExceptionType.badCertificate => ApiException(
        code: ApiErrorCode.networkError,
        message: 'The server certificate could not be verified.',
        statusCode: statusCode,
      ),
      DioExceptionType.badResponse => ApiException(
        code: _codeForStatus(statusCode),
        message: _fallbackMessage(exception),
        statusCode: statusCode,
      ),
    };
  }

  static String _codeForStatus(int? statusCode) {
    return switch (statusCode) {
      401 => ApiErrorCode.unauthorized,
      403 => ApiErrorCode.forbidden,
      404 => ApiErrorCode.notFound,
      409 => ApiErrorCode.conflict,
      422 => ApiErrorCode.validationError,
      429 => ApiErrorCode.rateLimited,
      _ => ApiErrorCode.unexpected,
    };
  }

  static String _fallbackMessage(DioException exception) {
    final statusCode = exception.response?.statusCode;
    if (statusCode != null) {
      return 'Request failed with status $statusCode.';
    }
    return 'An unexpected error occurred.';
  }

  @override
  String toString() =>
      'ApiException(code: $code, statusCode: $statusCode, message: $message)';
}
