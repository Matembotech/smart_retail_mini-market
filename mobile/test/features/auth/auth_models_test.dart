import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/features/auth/domain/auth_models.dart';

import '../../support/auth_fixtures.dart';

void main() {
  group('PermissionCode', () {
    test('covers all backend permission codes', () {
      expect(
        PermissionCode.values.map((code) => code.wireValue).toSet(),
        <String>{
          'view_dashboard_reports',
          'manage_products_prices',
          'process_pos_sales',
          'receive_purchases',
          'adjust_stock',
          'view_record_expenses',
          'void_refund_sale',
          'view_products',
          'view_inventory',
          'apply_discount',
        },
      );
    });

    test('parses known wire values and ignores unknown ones', () {
      expect(
        PermissionCode.fromWire('process_pos_sales'),
        PermissionCode.processPosSales,
      );
      expect(PermissionCode.fromWire('not_a_real_permission'), isNull);
      expect(PermissionCode.fromWire(null), isNull);
    });
  });

  group('AppUser', () {
    test('parses the backend UserSummary payload', () {
      final user = AppUser.fromJson(
        sampleUserJson(
          permissions: <String>[
            'view_products',
            'process_pos_sales',
            'future_permission',
          ],
        ),
      );

      expect(user.id, '11111111-1111-1111-1111-111111111111');
      expect(user.fullName, 'Asha Juma');
      expect(user.email, 'asha@example.com');
      expect(user.phone, '+255700000000');
      expect(user.username, 'asha');
      expect(user.role, UserRole.employee);
      expect(user.isActive, isTrue);
      expect(user.accountStatus, 'active');
      expect(user.isOwner, isFalse);
      expect(user.permissions, <PermissionCode>[
        PermissionCode.viewProducts,
        PermissionCode.processPosSales,
      ]);
      expect(user.mustChangePassword, isFalse);
      expect(user.lastLoginAt, DateTime.parse('2026-12-20T08:30:00Z'));
      expect(user.createdAt, DateTime.parse('2026-12-01T09:00:00.000Z'));
      expect(user.updatedAt, DateTime.parse('2026-12-20T08:30:00.000Z'));
    });

    test('grants every permission to the owner', () {
      final owner = AppUser.fromJson(
        sampleUserJson(role: 'owner', isOwner: true, permissions: const []),
      );

      expect(owner.role, UserRole.owner);
      expect(owner.isOwner, isTrue);
      for (final permission in PermissionCode.values) {
        expect(owner.hasPermission(permission), isTrue);
      }
    });

    test('checks explicit permissions for employees', () {
      final user = AppUser.fromJson(sampleUserJson());

      expect(user.hasPermission(PermissionCode.viewProducts), isTrue);
      expect(user.hasPermission(PermissionCode.processPosSales), isTrue);
      expect(user.hasPermission(PermissionCode.voidRefundSale), isFalse);
    });

    test('derives initials and display names safely', () {
      expect(AppUser.fromJson(sampleUserJson()).initials, 'AJ');
      expect(AppUser.fromJson(sampleUserJson(fullName: 'Asha')).initials, 'A');
      final unnamed = AppUser.fromJson(sampleUserJson(fullName: '   '));
      expect(unnamed.displayName, 'User');
      expect(unnamed.initials, 'U');
    });

    test('roundtrips through JSON', () {
      final user = AppUser.fromJson(sampleUserJson(mustChangePassword: true));
      final restored = AppUser.fromJson(user.toJson());

      expect(restored.id, user.id);
      expect(restored.fullName, user.fullName);
      expect(restored.role, user.role);
      expect(restored.permissions, user.permissions);
      expect(restored.mustChangePassword, isTrue);
      expect(restored.lastLoginAt, user.lastLoginAt);
      expect(restored.createdAt, user.createdAt);
      expect(restored.isOwner, user.isOwner);
      expect(restored.accountStatus, user.accountStatus);
    });

    test('copyWith updates the selected fields', () {
      final user = AppUser.fromJson(sampleUserJson());
      final updated = user.copyWith(
        fullName: 'Asha J. Juma',
        mustChangePassword: true,
        permissions: const <PermissionCode>[PermissionCode.viewInventory],
      );

      expect(updated.fullName, 'Asha J. Juma');
      expect(updated.mustChangePassword, isTrue);
      expect(updated.permissions, <PermissionCode>[
        PermissionCode.viewInventory,
      ]);
      expect(updated.id, user.id);
      expect(updated.role, user.role);
    });

    test('UserRole.fromWire defaults to employee for unknown roles', () {
      expect(UserRole.fromWire('owner'), UserRole.owner);
      expect(UserRole.fromWire('employee'), UserRole.employee);
      expect(UserRole.fromWire('admin'), UserRole.employee);
      expect(UserRole.fromWire(null), UserRole.employee);
    });
  });

  group('AuthSession', () {
    test('parses the AuthTokenResponse payload', () {
      final session = AuthSession.fromJson(sampleSessionJson());

      expect(session.accessToken, 'access-token-1');
      expect(session.refreshToken, 'refresh-token-1');
      expect(session.tokenType, 'bearer');
      expect(session.expiresIn, 900);
      expect(session.user.fullName, 'Asha Juma');
      expect(session.mustChangePassword, isFalse);
    });

    test('throws when the user payload is missing', () {
      expect(
        () => AuthSession.fromJson(<String, dynamic>{
          'access_token': 'a',
          'refresh_token': 'r',
        }),
        throwsFormatException,
      );
    });

    test('roundtrips through JSON', () {
      final session = AuthSession.fromJson(sampleSessionJson());
      final restored = AuthSession.fromJson(session.toJson());

      expect(restored.accessToken, session.accessToken);
      expect(restored.refreshToken, session.refreshToken);
      expect(restored.expiresIn, session.expiresIn);
      expect(restored.user.toJson(), session.user.toJson());
    });

    test('copyWith replaces the user while keeping tokens', () {
      final session = AuthSession.fromJson(
        sampleSessionJson(user: sampleUserJson(mustChangePassword: true)),
      );
      final updated = session.copyWith(
        user: session.user.copyWith(mustChangePassword: false),
      );

      expect(session.mustChangePassword, isTrue);
      expect(updated.mustChangePassword, isFalse);
      expect(updated.accessToken, session.accessToken);
      expect(updated.refreshToken, session.refreshToken);
    });
  });
}
