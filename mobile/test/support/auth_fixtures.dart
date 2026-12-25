import 'package:smart_retail_pos/features/auth/domain/auth_models.dart';

/// Sample `UserSummary` payload matching the backend identity schema.
Map<String, dynamic> sampleUserJson({
  String id = '11111111-1111-1111-1111-111111111111',
  String fullName = 'Asha Juma',
  String role = 'employee',
  bool isOwner = false,
  List<String> permissions = const <String>[
    'view_products',
    'process_pos_sales',
  ],
  bool mustChangePassword = false,
  String accountStatus = 'active',
}) {
  return <String, dynamic>{
    'id': id,
    'full_name': fullName,
    'email': 'asha@example.com',
    'phone': '+255700000000',
    'username': 'asha',
    'role': role,
    'is_active': true,
    'account_status': accountStatus,
    'is_owner': isOwner,
    'permissions': permissions,
    'created_by_user_id': null,
    'last_login_at': '2026-12-20T08:30:00Z',
    'must_change_password': mustChangePassword,
    'temporary_password_expires_at': null,
    'created_at': '2026-12-01T09:00:00.000Z',
    'updated_at': '2026-12-20T08:30:00.000Z',
  };
}

Map<String, dynamic> sampleSessionJson({
  String accessToken = 'access-token-1',
  String refreshToken = 'refresh-token-1',
  Map<String, dynamic>? user,
}) {
  return <String, dynamic>{
    'access_token': accessToken,
    'refresh_token': refreshToken,
    'token_type': 'bearer',
    'expires_in': 900,
    'user': user ?? sampleUserJson(),
  };
}

Map<String, dynamic> ownerSessionJson({bool mustChangePassword = false}) {
  return sampleSessionJson(
    user: sampleUserJson(
      id: '22222222-2222-2222-2222-222222222222',
      fullName: 'Ibrahim Maulid',
      role: 'owner',
      isOwner: true,
      permissions: const <String>[
        'view_dashboard_reports',
        'manage_products_prices',
        'process_pos_sales',
      ],
      mustChangePassword: mustChangePassword,
    ),
  );
}

AuthSession sampleSession({
  String accessToken = 'access-token-1',
  String refreshToken = 'refresh-token-1',
  Map<String, dynamic>? user,
}) {
  return AuthSession.fromJson(
    sampleSessionJson(
      accessToken: accessToken,
      refreshToken: refreshToken,
      user: user,
    ),
  );
}
