import 'package:flutter/foundation.dart';

enum UserRole {
  owner,
  employee;

  static UserRole fromWire(Object? value) {
    return value?.toString() == 'owner' ? UserRole.owner : UserRole.employee;
  }
}

/// Capability codes issued by the backend (`PermissionCode` in OpenAPI).
enum PermissionCode {
  viewDashboardReports('view_dashboard_reports'),
  manageProductsPrices('manage_products_prices'),
  processPosSales('process_pos_sales'),
  receivePurchases('receive_purchases'),
  adjustStock('adjust_stock'),
  viewRecordExpenses('view_record_expenses'),
  voidRefundSale('void_refund_sale'),
  viewProducts('view_products'),
  viewInventory('view_inventory'),
  applyDiscount('apply_discount');

  const PermissionCode(this.wireValue);

  final String wireValue;

  static PermissionCode? fromWire(Object? value) {
    for (final code in PermissionCode.values) {
      if (code.wireValue == value) return code;
    }
    return null;
  }
}

@immutable
class AppUser {
  const AppUser({
    required this.id,
    required this.fullName,
    required this.role,
    required this.isActive,
    required this.isOwner,
    required this.permissions,
    required this.mustChangePassword,
    required this.createdAt,
    required this.updatedAt,
    this.email,
    this.phone,
    this.username,
    this.accountStatus = 'active',
    this.createdByUserId,
    this.lastLoginAt,
    this.temporaryPasswordExpiresAt,
  });

  final String id;
  final String fullName;
  final String? email;
  final String? phone;
  final String? username;
  final UserRole role;
  final bool isActive;
  final String accountStatus;
  final bool isOwner;
  final List<PermissionCode> permissions;
  final String? createdByUserId;
  final DateTime? lastLoginAt;
  final bool mustChangePassword;
  final DateTime? temporaryPasswordExpiresAt;
  final DateTime createdAt;
  final DateTime updatedAt;

  String get displayName => fullName.trim().isEmpty ? 'User' : fullName.trim();

  String get initials {
    final parts = displayName
        .split(RegExp(r'\s+'))
        .where((part) => part.isNotEmpty)
        .toList();
    if (parts.isEmpty) return '?';
    if (parts.length == 1) {
      return parts.first.substring(0, 1).toUpperCase();
    }
    return (parts.first.substring(0, 1) + parts.last.substring(0, 1))
        .toUpperCase();
  }

  bool hasPermission(PermissionCode permission) {
    if (isOwner) return true;
    return permissions.contains(permission);
  }

  factory AppUser.fromJson(Map<String, dynamic> json) {
    final rawPermissions = json['permissions'];
    final permissions = <PermissionCode>[];
    if (rawPermissions is List) {
      for (final entry in rawPermissions) {
        final parsed = PermissionCode.fromWire(entry);
        if (parsed != null) permissions.add(parsed);
      }
    }
    final role = UserRole.fromWire(json['role']);
    return AppUser(
      id: (json['id'] ?? '').toString(),
      fullName: (json['full_name'] ?? '').toString(),
      email: json['email']?.toString(),
      phone: json['phone']?.toString(),
      username: json['username']?.toString(),
      role: role,
      isActive: json['is_active'] as bool? ?? true,
      accountStatus: (json['account_status'] ?? 'active').toString(),
      isOwner: json['is_owner'] as bool? ?? role == UserRole.owner,
      permissions: List.unmodifiable(permissions),
      createdByUserId: json['created_by_user_id']?.toString(),
      lastLoginAt: _parseDate(json['last_login_at']),
      mustChangePassword: json['must_change_password'] as bool? ?? false,
      temporaryPasswordExpiresAt: _parseDate(
        json['temporary_password_expires_at'],
      ),
      createdAt: _parseDate(json['created_at']) ?? DateTime.now().toUtc(),
      updatedAt: _parseDate(json['updated_at']) ?? DateTime.now().toUtc(),
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'id': id,
      'full_name': fullName,
      'email': email,
      'phone': phone,
      'username': username,
      'role': role.name,
      'is_active': isActive,
      'account_status': accountStatus,
      'is_owner': isOwner,
      'permissions': permissions.map((p) => p.wireValue).toList(),
      'created_by_user_id': createdByUserId,
      'last_login_at': lastLoginAt?.toUtc().toIso8601String(),
      'must_change_password': mustChangePassword,
      'temporary_password_expires_at': temporaryPasswordExpiresAt
          ?.toUtc()
          .toIso8601String(),
      'created_at': createdAt.toUtc().toIso8601String(),
      'updated_at': updatedAt.toUtc().toIso8601String(),
    };
  }

  AppUser copyWith({
    String? fullName,
    String? email,
    String? phone,
    String? username,
    bool? isActive,
    String? accountStatus,
    bool? mustChangePassword,
    List<PermissionCode>? permissions,
  }) {
    return AppUser(
      id: id,
      fullName: fullName ?? this.fullName,
      email: email ?? this.email,
      phone: phone ?? this.phone,
      username: username ?? this.username,
      role: role,
      isActive: isActive ?? this.isActive,
      accountStatus: accountStatus ?? this.accountStatus,
      isOwner: isOwner,
      permissions: permissions ?? this.permissions,
      createdByUserId: createdByUserId,
      lastLoginAt: lastLoginAt,
      mustChangePassword: mustChangePassword ?? this.mustChangePassword,
      temporaryPasswordExpiresAt: temporaryPasswordExpiresAt,
      createdAt: createdAt,
      updatedAt: updatedAt,
    );
  }

  static DateTime? _parseDate(Object? value) {
    if (value == null) return null;
    return DateTime.tryParse(value.toString());
  }
}

@immutable
class AuthSession {
  const AuthSession({
    required this.accessToken,
    required this.refreshToken,
    required this.tokenType,
    required this.expiresIn,
    required this.user,
  });

  final String accessToken;
  final String refreshToken;
  final String tokenType;
  final int expiresIn;
  final AppUser user;

  bool get mustChangePassword => user.mustChangePassword;

  factory AuthSession.fromJson(Map<String, dynamic> json) {
    final rawUser = json['user'];
    if (rawUser is! Map) {
      throw const FormatException('Auth response is missing the user payload.');
    }
    return AuthSession(
      accessToken: (json['access_token'] ?? '').toString(),
      refreshToken: (json['refresh_token'] ?? '').toString(),
      tokenType: (json['token_type'] ?? 'bearer').toString(),
      expiresIn: (json['expires_in'] as num?)?.toInt() ?? 0,
      user: AppUser.fromJson(Map<String, dynamic>.from(rawUser)),
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'access_token': accessToken,
      'refresh_token': refreshToken,
      'token_type': tokenType,
      'expires_in': expiresIn,
      'user': user.toJson(),
    };
  }

  AuthSession copyWith({AppUser? user}) {
    return AuthSession(
      accessToken: accessToken,
      refreshToken: refreshToken,
      tokenType: tokenType,
      expiresIn: expiresIn,
      user: user ?? this.user,
    );
  }
}
