import 'package:flutter/foundation.dart';

@immutable
class AppNotification {
  const AppNotification({
    required this.id,
    required this.channel,
    required this.kind,
    required this.subject,
    required this.body,
    required this.status,
    required this.createdAt,
    this.recipientUserId,
    this.recipientEmail,
    this.readAt,
  });

  final String id;
  final String channel;
  final String kind;
  final String? recipientUserId;
  final String? recipientEmail;
  final String subject;
  final String body;
  final String status;
  final DateTime? readAt;
  final DateTime createdAt;

  bool get isUnread => readAt == null;
  bool get isPermissionUpdate => kind == 'employee.permissions_updated';

  factory AppNotification.fromJson(Map<String, dynamic> json) {
    return AppNotification(
      id: (json['id'] ?? '').toString(),
      channel: (json['channel'] ?? 'in_app').toString(),
      kind: (json['kind'] ?? 'system').toString(),
      recipientUserId: json['recipient_user_id']?.toString(),
      recipientEmail: json['recipient_email']?.toString(),
      subject: (json['subject'] ?? 'Notification').toString(),
      body: (json['body'] ?? '').toString(),
      status: (json['status'] ?? 'sent').toString(),
      readAt: json['read_at'] == null
          ? null
          : DateTime.tryParse(json['read_at'].toString()),
      createdAt:
          DateTime.tryParse(json['created_at']?.toString() ?? '') ??
          DateTime.now().toUtc(),
    );
  }

  AppNotification copyWith({DateTime? readAt}) {
    return AppNotification(
      id: id,
      channel: channel,
      kind: kind,
      recipientUserId: recipientUserId,
      recipientEmail: recipientEmail,
      subject: subject,
      body: body,
      status: status,
      readAt: readAt ?? this.readAt,
      createdAt: createdAt,
    );
  }
}

@immutable
class NotificationListResult {
  const NotificationListResult({
    required this.items,
    required this.total,
    required this.unreadCount,
  });

  final List<AppNotification> items;
  final int total;
  final int unreadCount;

  factory NotificationListResult.fromJson(Map<String, dynamic> json) {
    final rawItems = json['items'];
    final items = rawItems is List
        ? rawItems
              .whereType<Map<dynamic, dynamic>>()
              .map(
                (item) =>
                    AppNotification.fromJson(Map<String, dynamic>.from(item)),
              )
              .toList(growable: false)
        : const <AppNotification>[];
    final total = (json['total'] as num?)?.toInt() ?? items.length;
    final unreadCount =
        (json['unread_count'] as num?)?.toInt() ??
        items.where((item) => item.isUnread).length;
    return NotificationListResult(
      items: items,
      total: total,
      unreadCount: unreadCount,
    );
  }
}
