import 'package:drift/native.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/app/app_routes.dart';
import 'package:smart_retail_pos/core/database/app_database.dart';
import 'package:smart_retail_pos/core/network/api_client.dart';
import 'package:smart_retail_pos/core/network/api_exception.dart';
import 'package:smart_retail_pos/core/storage/key_value_store.dart';
import 'package:smart_retail_pos/features/auth/application/auth_providers.dart';
import 'package:smart_retail_pos/features/auth/application/permission_providers.dart';
import 'package:smart_retail_pos/features/auth/data/auth_repository.dart';
import 'package:smart_retail_pos/features/auth/data/permission_cache_store.dart';
import 'package:smart_retail_pos/features/auth/domain/auth_models.dart';
import 'package:smart_retail_pos/features/employee/presentation/employee_navigation.dart';

class _InMemoryKeyValueStore implements KeyValueStore {
  final Map<String, String> _values = {};

  @override
  Future<void> delete(String key) async => _values.remove(key);

  @override
  Future<String?> read(String key) async => _values[key];

  @override
  Future<void> write(String key, String value) async => _values[key] = value;
}

class _FakeAuthRepository extends AuthRepository {
  _FakeAuthRepository({required this.onMe}) : super(_UnusedApiClient());

  AppUser Function() onMe;

  @override
  Future<AppUser> me() async => onMe();

  @override
  Future<void> logout({String? refreshToken, bool allSessions = false}) async {}
}

class _UnusedApiClient implements ApiClient {
  @override
  Future<T> delete<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) => throw UnimplementedError();

  @override
  Future<T> get<T>(
    String path, {
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) => throw UnimplementedError();

  @override
  Future<T> patch<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) => throw UnimplementedError();

  @override
  Future<T> post<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) => throw UnimplementedError();

  @override
  Future<T> put<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Map<String, String>? headers,
  }) => throw UnimplementedError();
}

AppUser _makeUser({
  required String id,
  required List<PermissionCode> permissions,
  UserRole role = UserRole.employee,
}) {
  final now = DateTime.utc(2026, 12, 25);
  return AppUser(
    id: id,
    fullName: 'User $id',
    username: 'user_$id',
    role: role,
    isActive: true,
    isOwner: role == UserRole.owner,
    permissions: permissions,
    mustChangePassword: false,
    createdAt: now,
    updatedAt: now,
  );
}

AuthSession _makeSession(AppUser user) {
  return AuthSession(
    accessToken: 'access-${user.id}',
    refreshToken: 'refresh-${user.id}',
    tokenType: 'bearer',
    expiresIn: 3600,
    user: user,
  );
}

void main() {
  late AppDatabase database;
  late PermissionCacheStore cacheStore;

  setUp(() {
    database = AppDatabase(NativeDatabase.memory());
    cacheStore = PermissionCacheStore(database);
  });

  tearDown(() async {
    await database.close();
  });

  group('Dynamic employee navigation & action gates', () {
    test('1. Employee with all permissions sees all 5 nav items', () {
      final state = PermissionState(
        userId: 'emp-all',
        isOwner: false,
        permissions: PermissionCode.values.toSet(),
        status: PermissionSyncStatus.loaded,
      );

      final items = buildEmployeeNavItems(state);
      expect(items.length, 5);
      expect(items.map((e) => e.id).toList(), [
        'pos',
        'products',
        'inventory',
        'reports',
        'expenses',
      ]);
      expect(state.canApplyDiscount, isTrue);
      expect(state.canVoidRefundSale, isTrue);
      expect(state.canManageProducts, isTrue);
      expect(state.canAdjustStock, isTrue);
      expect(state.canReceivePurchases, isTrue);
      // Owner-only backend actions remain false for employees.
      expect(state.canManageExpenseCategories, isFalse);
      expect(state.canGenerateReports, isFalse);
    });

    test('2. Employee with only process_pos_sales sees only POS', () {
      final state = PermissionState(
        userId: 'emp-pos',
        isOwner: false,
        permissions: const {PermissionCode.processPosSales},
        status: PermissionSyncStatus.loaded,
      );

      final items = buildEmployeeNavItems(state);
      expect(items.length, 1);
      expect(items.first.route, AppRoutes.posCheckout);
      expect(firstAllowedEmployeeRoute(state), AppRoutes.posCheckout);
      expect(state.canApplyDiscount, isFalse);
      expect(state.canVoidRefundSale, isFalse);
      expect(state.canAccessProducts, isFalse);
      expect(state.canAccessInventory, isFalse);
      expect(state.canAccessReports, isFalse);
      expect(state.canAccessExpenses, isFalse);
    });

    test('3. View products does not grant manage_products_prices', () {
      final state = PermissionState(
        userId: 'emp-prod',
        isOwner: false,
        permissions: const {PermissionCode.viewProducts},
        status: PermissionSyncStatus.loaded,
      );

      expect(state.canAccessProducts, isTrue);
      expect(state.canManageProducts, isFalse);
      expect(buildEmployeeNavItems(state).map((e) => e.id), ['products']);
      expect(firstAllowedEmployeeRoute(state), AppRoutes.employeeProducts);
    });

    test(
      '4. View inventory does not grant adjust_stock or receive_purchases',
      () {
        final state = PermissionState(
          userId: 'emp-inv',
          isOwner: false,
          permissions: const {PermissionCode.viewInventory},
          status: PermissionSyncStatus.loaded,
        );

        expect(state.canAccessInventory, isTrue);
        expect(state.canAdjustStock, isFalse);
        expect(state.canReceivePurchases, isFalse);
        expect(buildEmployeeNavItems(state).map((e) => e.id), ['inventory']);
      },
    );

    test('10. Employee with no permissions gets no nav items and NoPermissions route', () {
      const state = PermissionState(
        userId: 'emp-none',
        isOwner: false,
        permissions: <PermissionCode>{},
        status: PermissionSyncStatus.loaded,
      );

      expect(state.hasNoPermissions, isTrue);
      expect(buildEmployeeNavItems(state), isEmpty);
      expect(firstAllowedEmployeeRoute(state), AppRoutes.noPermissions);
    });
  });

  group('PermissionCacheStore isolation & persistence', () {
    test('9. Cached permissions are strictly scoped by userId and cleared on logout', () async {
      await cacheStore.save(
        userId: 'emp-1',
        permissions: const [PermissionCode.processPosSales],
      );
      await cacheStore.save(
        userId: 'emp-2',
        permissions: const [PermissionCode.viewInventory],
      );

      final emp1 = await cacheStore.load('emp-1');
      final emp2 = await cacheStore.load('emp-2');
      final emp3 = await cacheStore.load('emp-3');

      expect(emp1?.permissions, {PermissionCode.processPosSales});
      expect(emp2?.permissions, {PermissionCode.viewInventory});
      expect(emp3, isNull);

      await cacheStore.clearAll();
      expect(await cacheStore.load('emp-1'), isNull);
      expect(await cacheStore.load('emp-2'), isNull);
    });
  });

  group('PermissionController sync & offline fallback', () {
    test(
      '5 & 6. Granting and revoking permissions updates state live',
      () async {
        final kv = _InMemoryKeyValueStore();
        var serverUser = _makeUser(
          id: 'emp-live',
          permissions: const [PermissionCode.processPosSales],
        );
        final fakeRepo = _FakeAuthRepository(onMe: () => serverUser);

        final container = ProviderContainer(
          overrides: [
            appDatabaseProvider.overrideWithValue(database),
            keyValueStoreProvider.overrideWithValue(kv),
            authRepositoryProvider.overrideWithValue(fakeRepo),
          ],
        );
        addTearDown(container.dispose);

        // Seed active session.
        await container
            .read(authSessionStoreProvider)
            .save(_makeSession(serverUser));
        await container.read(authControllerProvider.future);

        // Trigger initial read.
        var state = container.read(permissionControllerProvider);
        expect(state.permissions, {PermissionCode.processPosSales});

        // Scenario 5: Owner grants view_inventory + apply_discount on web.
        serverUser = _makeUser(
          id: 'emp-live',
          permissions: const [
            PermissionCode.processPosSales,
            PermissionCode.viewInventory,
            PermissionCode.applyDiscount,
          ],
        );
        await container
            .read(permissionControllerProvider.notifier)
            .refresh(force: true);
        state = container.read(permissionControllerProvider);
        expect(state.canAccessPos, isTrue);
        expect(state.canAccessInventory, isTrue);
        expect(state.canApplyDiscount, isTrue);

        // Scenario 6: Owner revokes process_pos_sales.
        serverUser = _makeUser(
          id: 'emp-live',
          permissions: const [PermissionCode.viewInventory],
        );
        await container
            .read(permissionControllerProvider.notifier)
            .refresh(force: true);
        state = container.read(permissionControllerProvider);
        expect(state.canAccessPos, isFalse);
        expect(state.canAccessInventory, isTrue);
        expect(state.canApplyDiscount, isFalse);
      },
    );

    test(
      '8. Offline refresh falls back gracefully to cached Drift permissions',
      () async {
        final kv = _InMemoryKeyValueStore();
        final user = _makeUser(
          id: 'emp-offline',
          permissions: const [
            PermissionCode.processPosSales,
            PermissionCode.viewProducts,
          ],
        );
        await cacheStore.save(userId: user.id, permissions: user.permissions);

        final fakeRepo = _FakeAuthRepository(
          onMe: () => throw const ApiException(
            code: ApiErrorCode.networkError,
            message: 'No connection',
          ),
        );

        final container = ProviderContainer(
          overrides: [
            appDatabaseProvider.overrideWithValue(database),
            keyValueStoreProvider.overrideWithValue(kv),
            authRepositoryProvider.overrideWithValue(fakeRepo),
          ],
        );
        addTearDown(container.dispose);

        await container.read(authSessionStoreProvider).save(_makeSession(user));
        await container.read(authControllerProvider.future);
        container.read(permissionControllerProvider);

        await container
            .read(permissionControllerProvider.notifier)
            .refresh(force: true);

        final state = container.read(permissionControllerProvider);
        expect(state.isFromCache, isTrue);
        expect(state.status, PermissionSyncStatus.error);
        expect(state.permissions, {
          PermissionCode.processPosSales,
          PermissionCode.viewProducts,
        });
      },
    );
  });
}
