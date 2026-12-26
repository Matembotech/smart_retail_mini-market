import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../features/auth/application/auth_providers.dart';
import '../features/auth/application/permission_providers.dart';
import '../features/auth/domain/auth_models.dart';
import '../features/auth/presentation/account_states_screen.dart';
import '../features/auth/presentation/change_password_screen.dart';
import '../features/auth/presentation/sign_in_screen.dart';
import '../features/employee/presentation/employee_navigation.dart';
import '../features/employee/presentation/employee_products_screen.dart';
import '../features/employee/presentation/employee_state_screens.dart';
import '../features/notifications/presentation/notifications_screen.dart';
import '../features/onboarding/presentation/onboarding_screen.dart';
import '../features/owner/presentation/add_employee_screen.dart';
import '../features/owner/presentation/create_purchase_screen.dart';
import '../features/owner/presentation/employee_directory_screen.dart';
import '../features/owner/presentation/expenses_screen.dart';
import '../features/owner/presentation/inventory_screen.dart';
import '../features/owner/presentation/owner_dashboard_screen.dart';
import '../features/owner/presentation/owner_more_screen.dart';
import '../features/owner/presentation/permission_management_screen.dart';
import '../features/owner/presentation/purchase_detail_screen.dart';
import '../features/owner/presentation/purchases_screen.dart';
import '../features/owner/presentation/report_detail_screen.dart';
import '../features/owner/presentation/reports_screen.dart';
import '../features/owner/presentation/suppliers_screen.dart';
import '../features/pos/presentation/pos_screens.dart';
import '../features/pos/presentation/sales_history_screen.dart';
import '../features/splash/application/splash_hold_provider.dart';
import '../features/splash/presentation/splash_screen.dart';
import 'app_routes.dart';

/// Application router. Owners and employees share one login, then land on
/// the owner dashboard or the first employee section permitted by the backend.
final routerProvider = Provider<GoRouter>((ref) {
  final refreshNotifier = ValueNotifier<int>(0);
  ref.listen<bool>(splashHoldProvider, (_, _) => refreshNotifier.value++);
  ref.listen(authControllerProvider, (_, _) => refreshNotifier.value++);
  ref.listen(permissionControllerProvider, (previous, next) {
    if (previous == null || !previous.hasSamePermissionsAs(next)) {
      refreshNotifier.value++;
    }
  });
  ref.onDispose(refreshNotifier.dispose);

  return GoRouter(
    initialLocation: AppRoutes.splash,
    refreshListenable: refreshNotifier,
    redirect: (context, state) {
      final location = state.matchedLocation;
      final holdingSplash = !ref.read(splashHoldProvider);
      if (holdingSplash) {
        return location == AppRoutes.splash ? null : AppRoutes.splash;
      }

      final auth = ref.read(authControllerProvider);
      if (auth.isLoading) {
        return location == AppRoutes.splash ? null : AppRoutes.splash;
      }

      final session = auth.value;
      final isAuthEntry =
          location == AppRoutes.splash ||
          location == AppRoutes.onboarding ||
          location == AppRoutes.login;

      if (session == null) {
        if (location == AppRoutes.splash) return AppRoutes.onboarding;
        if (isAuthEntry || location == AppRoutes.accountStates) return null;
        return AppRoutes.login;
      }

      if (session.mustChangePassword) {
        return location == AppRoutes.changePassword
            ? null
            : AppRoutes.changePassword;
      }

      final permissions = ref.read(permissionControllerProvider);

      if (isAuthEntry || location == AppRoutes.changePassword) {
        return session.user.isOwner
            ? AppRoutes.ownerDashboard
            : firstAllowedEmployeeRoute(permissions);
      }

      // Owners always have full access.
      if (session.user.isOwner) {
        if (location == AppRoutes.noPermissions) {
          return AppRoutes.ownerDashboard;
        }
        return null;
      }

      // Employees must never access owner-only routes.
      if (location.startsWith('/owner')) {
        return AppRoutes.accessDenied;
      }

      // Employee with zero assigned permissions sees the friendly empty state.
      if (permissions.hasNoPermissions) {
        return location == AppRoutes.noPermissions
            ? null
            : AppRoutes.noPermissions;
      }

      // If permissions were newly granted while sitting on NoPermissions, move
      // straight to the first permitted section.
      if (location == AppRoutes.noPermissions) {
        return firstAllowedEmployeeRoute(permissions);
      }

      // Allow the access-denied fallback screen itself.
      if (location == AppRoutes.accessDenied) {
        return null;
      }

      // Enforce per-route employee permissions.
      final required = _requiredPermissionForEmployeeRoute(location);
      if (required != null && !permissions.hasPermission(required)) {
        return AppRoutes.accessDenied;
      }

      return null;
    },
    routes: <RouteBase>[
      GoRoute(
        path: AppRoutes.splash,
        builder: (context, state) => const SplashScreen(),
      ),
      GoRoute(
        path: AppRoutes.onboarding,
        builder: (context, state) => const OnboardingScreen(),
      ),
      GoRoute(
        path: AppRoutes.login,
        builder: (context, state) => const SignInScreen(),
      ),
      GoRoute(
        path: AppRoutes.changePassword,
        builder: (context, state) => const ChangePasswordScreen(),
      ),
      GoRoute(
        path: AppRoutes.accountStates,
        builder: (context, state) => const AccountStatesScreen(),
      ),
      GoRoute(
        path: AppRoutes.ownerDashboard,
        builder: (context, state) => const OwnerDashboardScreen(),
      ),
      GoRoute(
        path: AppRoutes.employeeDirectory,
        builder: (context, state) => const EmployeeDirectoryScreen(),
      ),
      GoRoute(
        path: AppRoutes.addEmployee,
        builder: (context, state) => const AddEmployeeScreen(),
      ),
      GoRoute(
        path: AppRoutes.permissionManagement,
        builder: (context, state) => PermissionManagementScreen(
          employee: state.extra is AppUser ? state.extra as AppUser : null,
        ),
      ),
      GoRoute(
        path: AppRoutes.ownerMore,
        builder: (context, state) => const OwnerMoreScreen(),
      ),
      GoRoute(
        path: AppRoutes.inventory,
        builder: (context, state) => const InventoryScreen(),
      ),
      GoRoute(
        path: AppRoutes.suppliers,
        builder: (context, state) => const SuppliersScreen(),
      ),
      GoRoute(
        path: AppRoutes.purchases,
        builder: (context, state) => const PurchasesScreen(),
      ),
      GoRoute(
        path: AppRoutes.createPurchase,
        builder: (context, state) => const CreatePurchaseScreen(),
      ),
      GoRoute(
        path: AppRoutes.purchaseDetail,
        builder: (context, state) =>
            PurchaseDetailScreen(purchaseId: state.pathParameters['id'] ?? ''),
      ),
      GoRoute(
        path: AppRoutes.expenses,
        builder: (context, state) => const ExpensesScreen(),
      ),
      GoRoute(
        path: AppRoutes.reports,
        builder: (context, state) => const ReportsScreen(),
      ),
      GoRoute(
        path: AppRoutes.reportDetail,
        builder: (context, state) =>
            ReportDetailScreen(reportId: state.pathParameters['id'] ?? ''),
      ),
      GoRoute(
        path: AppRoutes.posCheckout,
        builder: (context, state) => const PosCheckoutScreen(),
      ),
      GoRoute(
        path: AppRoutes.productSearch,
        builder: (context, state) => const ProductSearchScreen(),
      ),
      GoRoute(
        path: AppRoutes.currentSale,
        builder: (context, state) => const CurrentSaleScreen(),
      ),
      GoRoute(
        path: AppRoutes.paymentConfirmation,
        builder: (context, state) => const PaymentConfirmationScreen(),
      ),
      GoRoute(
        path: AppRoutes.receipt,
        builder: (context, state) => const ReceiptScreen(),
      ),
      GoRoute(
        path: AppRoutes.syncStatus,
        builder: (context, state) => const SyncStatusScreen(),
      ),
      GoRoute(
        path: AppRoutes.salesHistory,
        builder: (context, state) => const SalesHistoryScreen(),
      ),
      // Employee dynamic permission-gated routes
      GoRoute(
        path: AppRoutes.employeeProducts,
        builder: (context, state) => const EmployeeProductsScreen(),
      ),
      GoRoute(
        path: AppRoutes.employeeInventory,
        builder: (context, state) => const InventoryScreen(employeeMode: true),
      ),
      GoRoute(
        path: AppRoutes.employeeReports,
        builder: (context, state) => const ReportsScreen(employeeMode: true),
      ),
      GoRoute(
        path: AppRoutes.employeeExpenses,
        builder: (context, state) => const ExpensesScreen(employeeMode: true),
      ),
      GoRoute(
        path: AppRoutes.employeePurchases,
        builder: (context, state) => const PurchasesScreen(employeeMode: true),
      ),
      GoRoute(
        path: AppRoutes.employeePurchaseDetail,
        builder: (context, state) => PurchaseDetailScreen(
          purchaseId: state.pathParameters['id'] ?? '',
          employeeMode: true,
        ),
      ),
      GoRoute(
        path: AppRoutes.noPermissions,
        builder: (context, state) => const NoPermissionsScreen(),
      ),
      GoRoute(
        path: AppRoutes.accessDenied,
        builder: (context, state) => const AccessDeniedScreen(),
      ),
      GoRoute(
        path: AppRoutes.notifications,
        builder: (context, state) => const NotificationsScreen(),
      ),
    ],
  );
});

PermissionCode? _requiredPermissionForEmployeeRoute(String location) {
  if (location.startsWith('/pos')) {
    return PermissionCode.processPosSales;
  }
  if (location == AppRoutes.employeeProducts) {
    return PermissionCode.viewProducts;
  }
  if (location == AppRoutes.employeeInventory) {
    return PermissionCode.viewInventory;
  }
  if (location == AppRoutes.employeeReports) {
    return PermissionCode.viewDashboardReports;
  }
  if (location == AppRoutes.employeeExpenses) {
    return PermissionCode.viewRecordExpenses;
  }
  if (location.startsWith(AppRoutes.employeePurchases)) {
    return PermissionCode.receivePurchases;
  }
  return null;
}
