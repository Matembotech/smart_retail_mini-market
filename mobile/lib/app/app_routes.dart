/// Route paths for every Stitch screen in the project.
abstract final class AppRoutes {
  static const String splash = '/';
  static const String onboarding = '/onboarding';
  static const String login = '/login';
  static const String changePassword = '/change-password';
  static const String accountStates = '/account-states';

  // Owner area
  static const String ownerDashboard = '/owner';
  static const String ownerMore = '/owner/more';
  static const String employeeDirectory = '/owner/employees';
  static const String addEmployee = '/owner/employees/add';
  static const String permissionManagement = '/owner/permissions';
  static const String inventory = '/owner/inventory';
  static const String suppliers = '/owner/suppliers';
  static const String purchases = '/owner/purchases';
  static const String createPurchase = '/owner/purchases/new';
  static const String purchaseDetail = '/owner/purchases/:id';
  static String purchaseDetailPath(String purchaseId) =>
      '/owner/purchases/$purchaseId';
  static const String expenses = '/owner/expenses';
  static const String reports = '/owner/reports';
  static const String reportDetail = '/owner/reports/:id';
  static String reportDetailPath(String reportId) => '/owner/reports/$reportId';

  // POS area
  static const String posCheckout = '/pos';
  static const String productSearch = '/pos/search';
  static const String currentSale = '/pos/cart';
  static const String paymentConfirmation = '/pos/payment';
  static const String receipt = '/pos/receipt';
  static const String syncStatus = '/pos/sync';
  static const String salesHistory = '/pos/history';

  // Employee dynamic permission-gated area
  static const String employeeProducts = '/employee/products';
  static const String employeeInventory = '/employee/inventory';
  static const String employeeReports = '/employee/reports';
  static const String employeeExpenses = '/employee/expenses';
  static const String employeePurchases = '/employee/purchases';
  static const String employeePurchaseDetail = '/employee/purchases/:id';
  static String employeePurchaseDetailPath(String purchaseId) =>
      '/employee/purchases/$purchaseId';
  static const String noPermissions = '/employee/no-permissions';
  static const String accessDenied = '/access-denied';
  static const String notifications = '/notifications';
}
