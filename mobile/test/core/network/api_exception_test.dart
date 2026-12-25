import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/network/api_exception.dart';

DioException _badResponse(int statusCode, {Object? data}) {
  final options = RequestOptions(path: '/auth/login');
  return DioException(
    requestOptions: options,
    type: DioExceptionType.badResponse,
    response: Response<Object?>(
      requestOptions: options,
      statusCode: statusCode,
      data: data,
    ),
  );
}

void main() {
  group('ApiException.fromDioException', () {
    test('parses the backend error envelope', () {
      final exception = ApiException.fromDioException(
        _badResponse(
          401,
          data: <String, dynamic>{
            'error': <String, dynamic>{
              'code': 'PASSWORD_CHANGE_REQUIRED',
              'message': 'You must change your temporary password first.',
              'correlation_id': 'corr-123',
              'details': <String, dynamic>{
                'expires_at': '2026-12-21T00:00:00Z',
              },
            },
          },
        ),
      );

      expect(exception.code, ApiErrorCode.passwordChangeRequired);
      expect(
        exception.message,
        'You must change your temporary password first.',
      );
      expect(exception.statusCode, 401);
      expect(exception.correlationId, 'corr-123');
      expect(exception.details, <String, dynamic>{
        'expires_at': '2026-12-21T00:00:00Z',
      });
      expect(exception.isUnauthorized, isTrue);
      expect(exception.requiresPasswordChange, isTrue);
      expect(exception.requiresReauth, isFalse);
    });

    test('maps permission and reauth codes to helper flags', () {
      final forbidden = ApiException.fromDioException(
        _badResponse(
          403,
          data: <String, dynamic>{
            'error': <String, dynamic>{
              'code': 'PERMISSION_DENIED',
              'message': 'Missing permission.',
            },
          },
        ),
      );
      expect(forbidden.isForbidden, isTrue);
      expect(forbidden.correlationId, isNull);
      expect(forbidden.details, isNull);

      final reauth = ApiException.fromDioException(
        _badResponse(
          401,
          data: <String, dynamic>{
            'error': <String, dynamic>{
              'code': 'REAUTH_REQUIRED',
              'message': 'Confirm your password to continue.',
            },
          },
        ),
      );
      expect(reauth.requiresReauth, isTrue);

      final expired = ApiException.fromDioException(
        _badResponse(
          401,
          data: <String, dynamic>{
            'error': <String, dynamic>{
              'code': 'TEMPORARY_PASSWORD_EXPIRED',
              'message': 'Temporary password expired.',
            },
          },
        ),
      );
      expect(expired.temporaryPasswordExpired, isTrue);
    });

    test(
      'falls back to status-based codes when the body is not an envelope',
      () {
        expect(
          ApiException.fromDioException(_badResponse(404, data: 'Not found'))
              .code,
          ApiErrorCode.notFound,
        );
        expect(
          ApiException.fromDioException(_badResponse(409, data: 'Conflict'))
              .code,
          ApiErrorCode.conflict,
        );
        expect(
          ApiException.fromDioException(_badResponse(422, data: 'Invalid'))
              .code,
          ApiErrorCode.validationError,
        );
        expect(
          ApiException.fromDioException(_badResponse(429, data: 'Slow down'))
              .code,
          ApiErrorCode.rateLimited,
        );
      },
    );

    test('hides HTML error pages behind a friendly 5xx message', () {
      final exception = ApiException.fromDioException(
        _badResponse(502, data: '<html><body>Bad Gateway</body></html>'),
      );

      expect(exception.code, ApiErrorCode.unexpected);
      expect(exception.statusCode, 502);
      expect(exception.message, 'Request failed with status 502.');
    });

    test('maps transport failures', () {
      final options = RequestOptions(path: '/me');

      final timeout = ApiException.fromDioException(
        DioException(
          requestOptions: options,
          type: DioExceptionType.connectionTimeout,
        ),
      );
      expect(timeout.code, ApiErrorCode.timeout);
      expect(timeout.isNetworkError, isTrue);

      final receiveTimeout = ApiException.fromDioException(
        DioException(
          requestOptions: options,
          type: DioExceptionType.receiveTimeout,
        ),
      );
      expect(receiveTimeout.code, ApiErrorCode.timeout);

      final connection = ApiException.fromDioException(
        DioException(
          requestOptions: options,
          type: DioExceptionType.connectionError,
        ),
      );
      expect(connection.code, ApiErrorCode.networkError);
      expect(connection.isNetworkError, isTrue);

      final cancel = ApiException.fromDioException(
        DioException(requestOptions: options, type: DioExceptionType.cancel),
      );
      expect(cancel.code, ApiErrorCode.cancelled);

      final certificate = ApiException.fromDioException(
        DioException(
          requestOptions: options,
          type: DioExceptionType.badCertificate,
        ),
      );
      expect(certificate.code, ApiErrorCode.networkError);
      expect(certificate.message, contains('certificate'));
    });
  });
}
