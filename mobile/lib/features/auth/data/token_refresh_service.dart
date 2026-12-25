import 'package:dio/dio.dart';

import '../../../core/config/app_config.dart';
import '../../../core/network/api_endpoints.dart';
import '../../../core/storage/device_id_service.dart';
import '../domain/auth_models.dart';
import 'auth_session_store.dart';

/// Refreshes the access token using the rotating refresh token.
///
/// Uses a bare Dio client so it never recurses through the auth interceptor.
/// Concurrent refresh attempts share a single in-flight request.
class TokenRefreshService {
  TokenRefreshService({
    required AppConfig config,
    required this._store,
    required this._deviceIdService,
    Dio? dio,
  }) : _dio =
           dio ??
           Dio(
             BaseOptions(
               baseUrl: config.apiBaseUrl,
               connectTimeout: config.connectTimeout,
               receiveTimeout: config.receiveTimeout,
               sendTimeout: config.sendTimeout,
               headers: const {'Accept': 'application/json'},
               contentType: Headers.jsonContentType,
             ),
           );

  final AuthSessionStore _store;
  final DeviceIdService _deviceIdService;
  final Dio _dio;
  Future<bool>? _inFlight;

  Future<bool> refresh() {
    final current = _inFlight;
    if (current != null) return current;
    final future = _performRefresh();
    _inFlight = future;
    return future.whenComplete(() {
      _inFlight = null;
    });
  }

  Future<bool> _performRefresh() async {
    final currentSession = _store.session ?? await _store.load();
    final refreshToken = currentSession?.refreshToken;
    if (currentSession == null ||
        refreshToken == null ||
        refreshToken.isEmpty) {
      return false;
    }
    try {
      final response = await _dio.post<Map<String, dynamic>>(
        ApiEndpoints.authRefresh,
        data: <String, dynamic>{
          'refresh_token': refreshToken,
          'device_info': await _deviceIdService.deviceInfoLabel(),
        },
      );
      final data = response.data;
      if (data == null) return false;
      final refreshed = AuthSession.fromJson(data);
      await _store.save(refreshed);
      return true;
    } catch (_) {
      return false;
    }
  }
}
