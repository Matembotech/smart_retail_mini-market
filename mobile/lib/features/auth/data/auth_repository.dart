import '../../../core/network/api_client.dart';
import '../../../core/network/api_endpoints.dart';
import '../domain/auth_models.dart';

/// Authentication endpoints exposed by the backend identity module.
class AuthRepository {
  AuthRepository(this._apiClient);

  final ApiClient _apiClient;

  Future<AuthSession> login({
    required String identifier,
    required String password,
    String? deviceInfo,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.authLogin,
      data: <String, dynamic>{
        'identifier': identifier.trim(),
        'password': password,
        'device_info': ?deviceInfo,
      },
    );
    return AuthSession.fromJson(data);
  }

  Future<AuthSession> registerOwner({
    required String fullName,
    required String email,
    required String password,
    String? phone,
    String? username,
    String? deviceInfo,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.authRegister,
      data: <String, dynamic>{
        'full_name': fullName.trim(),
        'email': email.trim(),
        'password': password,
        if (phone != null && phone.trim().isNotEmpty) 'phone': phone.trim(),
        if (username != null && username.trim().isNotEmpty)
          'username': username.trim(),
        'device_info': ?deviceInfo,
      },
    );
    return AuthSession.fromJson(data);
  }

  Future<AppUser> me() async {
    final data = await _apiClient.get<Map<String, dynamic>>(ApiEndpoints.me);
    return AppUser.fromJson(data);
  }

  Future<AuthSession> changePassword({
    required String currentPassword,
    required String newPassword,
    String? deviceInfo,
  }) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.authChangePassword,
      data: <String, dynamic>{
        'current_password': currentPassword,
        'new_password': newPassword,
        'device_info': ?deviceInfo,
      },
    );
    return AuthSession.fromJson(data);
  }

  Future<void> logout({String? refreshToken, bool allSessions = false}) async {
    await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.authLogout,
      data: <String, dynamic>{
        'refresh_token': ?refreshToken,
        'all_sessions': allSessions,
      },
    );
  }

  Future<String> reauthenticate({required String password}) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      ApiEndpoints.authReauthenticate,
      data: <String, dynamic>{'password': password},
    );
    return (data['reauth_token'] ?? '').toString();
  }
}
