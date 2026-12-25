/// REST paths relative to `API_BASE_URL` (for example `http://host:8000/api/v1`).
abstract final class ApiEndpoints {
  // Authentication & identity
  static const String authRegister = '/auth/register';
  static const String authBootstrapOwner = '/auth/bootstrap-owner';
  static const String authLogin = '/auth/login';
  static const String authRefresh = '/auth/refresh';
  static const String authLogout = '/auth/logout';
  static const String authReauthenticate = '/auth/reauthenticate';
  static const String authChangePassword = '/auth/change-password';
  static const String me = '/me';

  // Employees & permissions (owner only)
  static const String employees = '/employees';
  static String employee(String userId) => '/employees/$userId';
  static String employeePermissions(String userId) =>
      '/employees/$userId/permissions';
  static String employeeActivity(String userId) =>
      '/employees/$userId/activity';
  static String employeeTemporaryCredential(String userId) =>
      '/employees/$userId/temporary-credential';
  static String employeeExpireTemporaryCredential(String userId) =>
      '/employees/$userId/temporary-credential/expire';
  static String employeeResetPassword(String userId) =>
      '/employees/$userId/reset-password';

  // Catalogue & inventory
  static const String categories = '/categories';
  static const String units = '/units';
  static const String products = '/products';
  static const String barcodes = '/barcodes';
  static const String inventory = '/inventory';
  static const String inventoryLowStock = '/inventory/low-stock';
  static const String inventoryMovements = '/inventory/movements';
  static const String inventoryAdjust = '/inventory/adjust';
  static String inventoryReorderLevel(String productId) =>
      '/inventory/$productId/reorder-level';

  // Suppliers & purchasing
  static const String suppliers = '/suppliers';
  static String supplier(String supplierId) => '/suppliers/$supplierId';
  static const String purchases = '/purchases';
  static String purchase(String purchaseId) => '/purchases/$purchaseId';
  static String purchaseReceive(String purchaseId) =>
      '/purchases/$purchaseId/receive';
  static String purchaseCancel(String purchaseId) =>
      '/purchases/$purchaseId/cancel';

  // POS, sales & payments
  static const String sales = '/sales';
  static const String salesDrafts = '/sales/drafts';
  static String sale(String saleId) => '/sales/$saleId';
  static String saleItems(String saleId) => '/sales/$saleId/items';
  static String saleDiscount(String saleId) => '/sales/$saleId/discount';
  static String saleComplete(String saleId) => '/sales/$saleId/complete';
  static String saleReceipt(String saleId) => '/sales/$saleId/receipt';
  static String saleVoid(String saleId) => '/sales/$saleId/void';
  static String saleRefund(String saleId) => '/sales/$saleId/refund';
  static String salePaymentAttempts(String saleId) =>
      '/sales/$saleId/payment-attempts';
  static String salePayments(String saleId) => '/sales/$saleId/payments';
  static String paymentReconcile(String paymentId) =>
      '/payments/$paymentId/reconcile';

  // Offline sync
  static const String syncSales = '/sync/sales';
  static const String syncOperations = '/sync/operations';
  static String syncOperation(String operationId) =>
      '/sync/operations/$operationId';
  static String syncOperationResolve(String operationId) =>
      '/sync/operations/$operationId/resolve';

  // Finance, dashboard & reporting
  static const String expenseCategories = '/expense-categories';
  static const String expenses = '/expenses';
  static const String expensesSummary = '/expenses/summary';
  static const String dashboardSummary = '/dashboard/summary';
  static const String monthlyReports = '/reports/monthly';
  static const String monthlyReportGenerate = '/reports/monthly/generate';
  static const String monthlyReportProcessPending =
      '/reports/monthly/process-pending';
  static String monthlyReport(String reportId) => '/reports/monthly/$reportId';
  static String monthlyReportDownload(String reportId) =>
      '/reports/monthly/$reportId/download';
  static String monthlyReportRetry(String reportId) =>
      '/reports/monthly/$reportId/retry';
  static const String notifications = '/notifications';
  static const String notificationsProcessDue = '/notifications/process-due';
  static String notification(String notificationId) =>
      '/notifications/$notificationId';
  static String notificationRetry(String notificationId) =>
      '/notifications/$notificationId/retry';
  static const String schedulerStatus = '/scheduler/status';
  static const String schedulerRun = '/scheduler/run';
  static const String monitoringOperations = '/monitoring/operations';
  static const String auditLogs = '/audit-logs';
}
