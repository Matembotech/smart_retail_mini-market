# Dashboard analytics: required backend contract

The redesigned web dashboard (`web/app/(dashboard)/dashboard/page.tsx`) consumes
only live backend responses. Period filters call the existing endpoint:

```
GET /api/v1/dashboard/summary?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD
```

The endpoint already accepts inclusive local-date bounds in `start_date` and
`end_date`, and its response returns the period totals used by the KPI cards,
Sales Breakdown, Payments by Method chart, Purchases & Expenses, Low Stock
Alerts, and the period/generated timestamp.

Two items requested for the dashboard are not exposed by any suitable existing
endpoint:

1. **Sales Performance history** — sales totals grouped into daily / weekly /
   monthly buckets over the selected period.
2. **Top Selling Products** — a ranked product list for the selected period on
   the dashboard summary.

## Why existing endpoints are not reused

- `GET /api/v1/dashboard/summary` returns aggregate totals only; it has no
  time-series buckets and no product breakdown.
- `GET /api/v1/pos/sales` (`/sales`) is a paginated transaction list (maximum
  `limit=200`) filtered by `created_at`, and list rows do not include line
  items. It is not a reporting/aggregation endpoint and cannot reliably produce
  a full-period trend or product ranking.
- `POST /api/v1/reports/monthly/generate` + `GET /api/v1/reports/monthly/{id}`
  produce a persisted full-calendar-month report (owner-only generation with
  delivery side effects). Its `content` includes `top_selling_products` for a
  whole month only, so it cannot power Today / This Week / custom date filters
  or the live dashboard.

Until the backend is extended, the frontend renders explicit unavailable/empty
states. It does **not** invent endpoints, fake history, or derive trends from
aggregate totals.

## Required extension: `GET /api/v1/dashboard/summary`

Keep all existing request parameters, permissions (`VIEW_DASHBOARD_REPORTS` or
`VIEW_RECORD_EXPENSES`), response fields and semantics unchanged, and add two
optional response fields:

```jsonc
{
  // ...existing DashboardSummaryResponse fields...
  "sales_trend": {
    "granularity": "day",              // "day" | "week" | "month"
    "points": [
      {
        "bucket_start": "2026-12-01",  // ISO date, inclusive start of bucket
        "bucket_end": "2026-12-01",    // ISO date, inclusive end of bucket
        "label": "01 Dec",             // optional display label
        "net_sales": "123456.00",      // decimal string
        "gross_sales": "130000.00",    // decimal string
        "discounts_total": "4000.00",  // decimal string (optional)
        "refunds_total": "2544.00",    // decimal string (optional)
        "completed_transactions": 12   // completed sales in the bucket
      }
    ]
  },
  "top_selling_products": [
    {
      "product_id": "uuid",
      "product_name": "Sugar 1kg",
      "quantity_sold": "42.0000",
      "base_quantity_sold": "42.0000", // optional, already produced by _top_products
      "revenue": "126000.00"           // decimal string
    }
  ]
}
```

### Semantics and edge cases

- **Period**: use the same `start_date` / `end_date` parameters and inclusive
  local-day bounds (`day_bounds` in `backend/app/modules/reporting/service.py`)
  with `settings.app_timezone` and `settings.default_currency` (TZS).
- **Sales metrics per bucket**: apply the same formulas as `_sales_metrics` in
  the reporting service so the sum of buckets reconciles with the top-level
  `sales` totals for the period:
  - effective sale time is `coalesce(Sale.completed_at, Sale.created_at)` (the
    existing `_sale_period_filter`);
  - `gross_sales` and `discounts_total` include `completed` and `refunded`
    sales; `net_sales = gross_sales - discounts_total - refunds_total`;
  - `refunds_total` comes from `SaleCorrection` rows with
    `correction_type = "refund"` assigned to the bucket containing
    `created_at`;
  - `completed_transactions` counts `completed` sales in the bucket.
- **Buckets**: return buckets in ascending `bucket_start` order with zero-filled
  buckets covering the whole selected range (so gaps are visible). Recommended
  granularity: `day` when the range spans 31 days or fewer (Today, This Week,
  This Month, short custom ranges), `week` (Monday–Sunday in local time) for
  32–120 days, and `month` for longer ranges such as This Year. If no sales
  exist, return `points: []` (or zero-filled points) with the chosen granularity.
- **Top products**: reuse the existing `_top_products(db, start_at, end_at)`
  calculation (completed + refunded sales, grouped by product and name snapshot,
  ordered by revenue descending, limit 10). Return `[]` when there are no sales.
- **Validation / failures**: reject `end_date < start_date` with the existing
  `422 VALIDATION_ERROR` behavior. Both new fields are optional (may be omitted
  or `null`) so older clients and partial deployments remain compatible; the
  dashboard already falls back to its unavailable state when they are absent.

### Frontend readiness

`web/lib/dashboard-types.ts` declares `sales_trend` and `top_selling_products`
on `DashboardSummary`. The Sales Performance line chart and the Top Selling
Products ranked list render automatically as soon as these fields are returned;
no additional frontend contract changes are needed.
