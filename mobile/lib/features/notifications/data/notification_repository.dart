import '../../../core/network/api_client.dart';
import '../../../core/network/api_endpoints.dart';
import 'notification_models.dart';

/// Fetches and updates notifications scoped strictly to the signed-in user
/// (the backend enforces `recipient_user_id == auth.user.id` for employees).
class NotificationRepository {
  NotificationRepository(this._apiClient);

  final ApiClient _apiClient;

  Future<NotificationListResult> list({int limit = 50, int offset = 0}) async {
    final data = await _apiClient.get<Map<String, dynamic>>(
      ApiEndpoints.notifications,
      queryParameters: <String, dynamic>{'limit': limit, 'offset': offset},
    );
    return NotificationListResult.fromJson(data);
  }

  Future<AppNotification> markAsRead(String notificationId) async {
    final data = await _apiClient.post<Map<String, dynamic>>(
      '${ApiEndpoints.notification(notificationId)}/read',
    );
    return AppNotification.fromJson(data);
  }

  Future<void> markAllAsRead() async {
    await _apiClient.post<Map<String, dynamic>>(
      '${ApiEndpoints.notifications}/read-all',
    );
  }
}
