/**
 * Types for the owner dashboard API and dashboard-only view models.
 *
 * `sales_trend` and `top_selling_products` are optional because the current
 * backend does not expose them yet. The dashboard renders a proper unavailable
 * state until the contract documented in `docs/DASHBOARD_ANALYTICS_API.md` is
 * implemented; nothing is fabricated on the client.
 */

export type DashboardRange = "today" | "week" | "month" | "year" | "custom";

export type PeriodInfo = {
  start_date: string;
  end_date: string;
  start_at?: string;
  end_at?: string;
  timezone: string;
  currency: string;
};

export type SalesSummary = {
  gross_sales: string;
  discounts_total: string;
  refunds_total: string;
  voided_total: string;
  net_sales: string;
  cost_of_goods_sold: string;
  estimated_gross_margin: string;
  completed_transactions: number;
  voided_transactions: number;
  refunded_transactions: number;
  draft_transactions: number;
  total_transactions: number;
  average_transaction_value: string;
  sales_with_pending_payment?: number;
};

export type PaymentMethodSummary = {
  method: string;
  status: string;
  transaction_count: number;
  total_amount: string;
};

export type LowStockProduct = {
  product_id: string;
  product_name: string;
  base_unit_symbol: string;
  on_hand_base_qty: string;
  reorder_level: string;
  is_low_stock?: boolean;
};

export type InventorySummary = {
  product_count: number;
  total_base_quantity: string;
  total_stock_value: string;
  low_stock_count: number;
  low_stock_products: LowStockProduct[];
};

export type PurchaseSummary = {
  purchase_count: number;
  total_cost: string;
};

export type ExpenseCategoryTotal = {
  category_id: string | null;
  category_name: string;
  expense_count: number;
  total_amount: string;
};

export type ExpenseSummary = {
  expense_count: number;
  total_amount: string;
  by_category?: ExpenseCategoryTotal[];
};

export type EmployeeActivitySummary = {
  employee_id: string;
  employee_name: string | null;
  sales_count: number;
  gross_sales: string;
  discounts_total: string;
  net_sales: string;
  void_count: number;
  refund_count: number;
};

export type SyncSummary = {
  pending: number;
  synced: number;
  conflict: number;
  failed: number;
};

export type SalesTrendGranularity = "day" | "week" | "month";

export type SalesTrendPoint = {
  /** ISO date (or ISO datetime) marking the start of the bucket. */
  bucket_start: string;
  /** Optional ISO date marking the end of the bucket (inclusive). */
  bucket_end?: string | null;
  /** Optional display label supplied by the backend. */
  label?: string | null;
  net_sales: string;
  gross_sales?: string | null;
  discounts_total?: string | null;
  refunds_total?: string | null;
  completed_transactions?: number | null;
};

export type SalesTrend = {
  granularity?: SalesTrendGranularity;
  points: SalesTrendPoint[];
};

export type TopSellingProduct = {
  product_id: string;
  product_name: string;
  quantity_sold: string;
  base_quantity_sold?: string | null;
  revenue?: string | null;
};

export type DashboardSummary = {
  period: PeriodInfo;
  sales: SalesSummary;
  payments_by_method: PaymentMethodSummary[];
  inventory: InventorySummary;
  purchases: PurchaseSummary;
  expenses: ExpenseSummary;
  employee_activity?: EmployeeActivitySummary[];
  sync: SyncSummary;
  generated_at: string;
  /** Requires backend extension — see docs/DASHBOARD_ANALYTICS_API.md. */
  sales_trend?: SalesTrend | null;
  /** Requires backend extension — see docs/DASHBOARD_ANALYTICS_API.md. */
  top_selling_products?: TopSellingProduct[] | null;
};
