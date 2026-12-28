import Link from "next/link";

import { KpiCard } from "@/components/dashboard/kpi-card";
import { PaymentsByMethod } from "@/components/dashboard/payments-by-method";
import { SalesLineChart } from "@/components/dashboard/sales-line-chart";
import { SalesRangeFilters } from "@/components/dashboard/sales-range-filters";
import { SectionCard } from "@/components/dashboard/section-card";
import { TopSellingProducts } from "@/components/dashboard/top-selling-products";
import { apiFetch } from "@/lib/api";
import {
  resolveDashboardPeriod,
  type SearchParamsRecord,
} from "@/lib/dashboard-period";
import type { DashboardSummary } from "@/lib/dashboard-types";
import {
  formatDate,
  formatDateTime,
  formatMoney,
  formatQuantity,
} from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Dashboard · Smart Retail Management" };

export default async function DashboardPage({
  searchParams,
}: {
  searchParams: Promise<SearchParamsRecord>;
}) {
  const params = await searchParams;
  const periodSelection = resolveDashboardPeriod(params);
  const query = new URLSearchParams({
    start_date: periodSelection.startDate,
    end_date: periodSelection.endDate,
  });
  const summary = await apiFetch<DashboardSummary>(
    `/dashboard/summary?${query.toString()}`,
  );
  const { sales, inventory, sync, purchases, expenses, period } = summary;

  const periodRangeLabel =
    period.start_date === period.end_date
      ? formatDate(period.start_date)
      : `${formatDate(period.start_date)} – ${formatDate(period.end_date)}`;

  const trendPoints = summary.sales_trend?.points ?? null;
  const topProducts = summary.top_selling_products;

  return (
    <>
      <section
        aria-label="Key performance metrics"
        className="grid grid-cols-1 gap-md sm:grid-cols-2 sm:gap-lg lg:grid-cols-4"
      >
        <KpiCard
          label="Net Sales"
          value={formatMoney(sales.net_sales)}
          hint={`${sales.completed_transactions} completed sales · Avg ${formatMoney(
            sales.average_transaction_value,
          )}`}
          icon="payments"
          tone="sales"
        />
        <KpiCard
          label="Gross Margin"
          value={formatMoney(sales.estimated_gross_margin)}
          hint={`COGS ${formatMoney(sales.cost_of_goods_sold)}`}
          icon="trending_up"
          tone="margin"
        />
        <KpiCard
          label="Low Stock Items"
          value={`${inventory.low_stock_count} SKUs`}
          hint={`${inventory.product_count} products · Stock value ${formatMoney(
            inventory.total_stock_value,
          )}`}
          icon="warning"
          tone="low-stock"
        />
        <KpiCard
          label="Sync Conflicts"
          value={`${sync.conflict} conflicts`}
          hint={`${sync.pending} pending · ${sync.failed} failed · ${sync.synced} synced`}
          icon="sync"
          tone="sync"
        />
      </section>

      <SectionCard
        title="Sales Performance"
        subtitle={`Net sales over time · ${periodRangeLabel} · ${period.timezone}`}
        action={<SalesRangeFilters period={periodSelection} />}
      >
        <SalesLineChart
          data={trendPoints}
          periodSummary={{
            label: periodSelection.label,
            netSales: formatMoney(sales.net_sales),
            grossSales: formatMoney(sales.gross_sales),
            completedTransactions: sales.completed_transactions,
          }}
          unavailableMessage="Daily sales history is not exposed by the reporting API yet. The totals below reflect the selected period from the live dashboard summary."
        />
      </SectionCard>

      <section
        aria-label="Secondary analytics"
        className="grid gap-lg [grid-template-columns:repeat(auto-fit,minmax(min(100%,22rem),1fr))]"
      >
        <SectionCard
          title="Payments by Method"
          subtitle={`Payment collections · ${periodRangeLabel}`}
        >
          <PaymentsByMethod payments={summary.payments_by_method} />
        </SectionCard>

        <SectionCard
          title="Top Selling Products"
          subtitle="Ranked by sales amount for the selected period"
        >
          <TopSellingProducts products={topProducts} />
        </SectionCard>
      </section>

      <section
        aria-label="Financial overview"
        className="grid gap-lg [grid-template-columns:repeat(auto-fit,minmax(min(100%,22rem),1fr))]"
      >
        <SectionCard
          title="Sales Breakdown"
          subtitle="How gross sales reconcile to net sales"
        >
          <dl className="flex min-w-0 flex-col gap-sm">
            <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-md gap-y-xs rounded-md bg-light-surface px-md py-md sm:px-lg">
              <dt className="min-w-0 break-words font-body text-body-md text-light-on-surface-muted">
                Gross Sales
              </dt>
              <dd className="ml-auto min-w-0 break-words text-right font-mono text-mono-md text-light-on-surface">
                {formatMoney(sales.gross_sales)}
              </dd>
            </div>
            <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-md gap-y-xs rounded-md bg-light-surface px-md py-md sm:px-lg">
              <dt className="min-w-0 break-words font-body text-body-md text-light-on-surface-muted">
                Discounts
              </dt>
              <dd className="ml-auto min-w-0 break-words text-right font-mono text-mono-md text-light-on-surface">
                - {formatMoney(sales.discounts_total)}
              </dd>
            </div>
            <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-md gap-y-xs rounded-md bg-light-surface px-md py-md sm:px-lg">
              <dt className="min-w-0 break-words font-body text-body-md text-light-on-surface-muted">
                Refunds
              </dt>
              <dd className="ml-auto min-w-0 break-words text-right font-mono text-mono-md text-light-on-surface">
                - {formatMoney(sales.refunds_total)}
              </dd>
            </div>

            <div className="mt-xs flex min-w-0 flex-wrap items-center justify-between gap-x-md gap-y-sm rounded-md bg-primary px-md py-md text-on-primary shadow-sm sm:px-lg sm:py-lg">
              <div className="min-w-0">
                <dt className="break-words font-label text-label-lg font-semibold text-on-primary">
                  Net Sales
                </dt>
                <p className="mt-0.5 break-words font-body text-body-sm text-on-primary/75">
                  Gross sales less discounts and refunds
                </p>
              </div>
              <dd className="ml-auto min-w-0 break-words text-right font-mono text-mono-lg text-on-primary">
                {formatMoney(sales.net_sales)}
              </dd>
            </div>

            <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-md gap-y-xs rounded-md border border-light-outline-variant px-md py-md sm:px-lg">
              <div className="min-w-0">
                <dt className="break-words font-body text-body-md text-light-on-surface-muted">
                  Voided Sales
                </dt>
                <p className="break-words font-body text-body-sm text-light-on-surface-muted">
                  Excluded from net sales · {sales.voided_transactions} voided{" "}
                  {sales.voided_transactions === 1
                    ? "transaction"
                    : "transactions"}
                </p>
              </div>
              <dd className="ml-auto min-w-0 break-words text-right font-mono text-mono-md text-light-on-surface">
                {formatMoney(sales.voided_total)}
              </dd>
            </div>
          </dl>
        </SectionCard>

        <SectionCard
          title="Purchases & Expenses"
          subtitle={`Purchasing and operating spend · ${periodRangeLabel}`}
        >
          <dl className="grid min-w-0 grid-cols-1 gap-md [grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr))]">
            <div className="flex min-w-0 flex-col gap-md rounded-lg border border-light-outline-variant bg-light-surface p-md sm:p-lg">
              <dt className="flex items-center gap-sm font-label text-label-lg font-semibold text-light-on-surface">
                <span
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-primary-tint text-primary"
                  aria-hidden="true"
                >
                  <span className="material-symbols-outlined text-[18px]">
                    shopping_cart
                  </span>
                </span>
                <span className="min-w-0 break-words">Purchases</span>
              </dt>
              <dd className="flex min-w-0 flex-col gap-sm font-body text-body-md">
                <div className="flex min-w-0 items-center justify-between gap-md">
                  <span className="min-w-0 break-words text-light-on-surface-muted">
                    Purchase orders
                  </span>
                  <span className="shrink-0 font-mono text-mono-md text-light-on-surface">
                    {purchases.purchase_count}
                  </span>
                </div>
                <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-md gap-y-xs">
                  <span className="min-w-0 break-words text-light-on-surface-muted">
                    Total purchase cost
                  </span>
                  <span className="ml-auto min-w-0 break-words text-right font-mono text-mono-md text-light-on-surface">
                    {formatMoney(purchases.total_cost)}
                  </span>
                </div>
              </dd>
            </div>

            <div className="flex min-w-0 flex-col gap-md rounded-lg border border-light-outline-variant bg-light-surface p-md sm:p-lg">
              <dt className="flex items-center gap-sm font-label text-label-lg font-semibold text-light-on-surface">
                <span
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-warning-container text-on-warning-container"
                  aria-hidden="true"
                >
                  <span className="material-symbols-outlined text-[18px]">
                    receipt_long
                  </span>
                </span>
                <span className="min-w-0 break-words">Expenses</span>
              </dt>
              <dd className="flex min-w-0 flex-col gap-sm font-body text-body-md">
                <div className="flex min-w-0 items-center justify-between gap-md">
                  <span className="min-w-0 break-words text-light-on-surface-muted">
                    Expense entries
                  </span>
                  <span className="shrink-0 font-mono text-mono-md text-light-on-surface">
                    {expenses.expense_count}
                  </span>
                </div>
                <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-md gap-y-xs">
                  <span className="min-w-0 break-words text-light-on-surface-muted">
                    Total expenses
                  </span>
                  <span className="ml-auto min-w-0 break-words text-right font-mono text-mono-md text-light-on-surface">
                    {formatMoney(expenses.total_amount)}
                  </span>
                </div>
              </dd>
            </div>
          </dl>
        </SectionCard>
      </section>

      <SectionCard
        title="Low Stock Alerts"
        subtitle="Items at or below their reorder threshold"
        action={
          <Link
            href="/inventory"
            className="inline-flex min-h-10 items-center gap-xs rounded-sm border border-light-outline-variant bg-light-surface px-md py-sm font-label text-label-md text-primary transition-colors hover:bg-primary-tint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            View inventory
            <span
              className="material-symbols-outlined text-[16px]"
              aria-hidden="true"
            >
              arrow_forward
            </span>
          </Link>
        }
      >
        {inventory.low_stock_products.length === 0 ? (
          <div className="flex min-h-40 w-full min-w-0 flex-col items-center justify-center gap-sm rounded-lg border border-dashed border-light-outline-variant bg-light-surface px-lg py-xl text-center">
            <span
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-success-container text-success"
              aria-hidden="true"
            >
              <span className="material-symbols-outlined text-[22px]">
                check_circle
              </span>
            </span>
            <h3 className="break-words font-headline text-title-md text-light-on-surface">
              Stock levels are healthy
            </h3>
            <p className="mx-auto w-full max-w-[28rem] break-words font-body text-body-md text-light-on-surface-muted">
              Every product is above its reorder level.
            </p>
          </div>
        ) : (
          <>
            {/* Mobile (<768px): stacked cards so the page never scrolls sideways. */}
            <ul className="flex min-w-0 flex-col gap-sm md:hidden">
              {inventory.low_stock_products.map((item) => (
                <li
                  key={item.product_id}
                  className="min-w-0 rounded-md border border-light-outline-variant bg-light-surface p-md"
                >
                  <div className="flex min-w-0 flex-wrap items-start justify-between gap-sm">
                    <Link
                      href={`/products/${item.product_id}`}
                      className="min-w-0 break-words rounded-xs font-title text-title-sm text-light-on-surface hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {item.product_name}
                    </Link>
                    <span className="inline-flex shrink-0 items-center gap-xs whitespace-nowrap rounded-full bg-kpi-low-stock px-sm py-xs font-label text-label-sm text-white">
                      <span
                        className="h-1.5 w-1.5 rounded-full bg-white"
                        aria-hidden="true"
                      />
                      Low stock
                    </span>
                  </div>
                  <dl className="mt-sm grid grid-cols-2 gap-sm">
                    <div className="min-w-0">
                      <dt className="font-label text-label-md text-light-on-surface-muted">
                        In stock
                      </dt>
                      <dd className="mt-0.5 break-words font-mono text-mono-sm text-light-on-surface">
                        {formatQuantity(item.on_hand_base_qty)}{" "}
                        {item.base_unit_symbol}
                      </dd>
                    </div>
                    <div className="min-w-0">
                      <dt className="font-label text-label-md text-light-on-surface-muted">
                        Reorder level
                      </dt>
                      <dd className="mt-0.5 break-words font-mono text-mono-sm text-light-on-surface-muted">
                        {formatQuantity(item.reorder_level)}{" "}
                        {item.base_unit_symbol}
                      </dd>
                    </div>
                  </dl>
                </li>
              ))}
            </ul>

            {/* Tablet & desktop (>=768px): scrollable data table. */}
            <div
              role="region"
              aria-label="Low stock alerts table"
              tabIndex={0}
              className="-mx-lg hidden overflow-x-auto px-lg pb-1 scrollbar-thin focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:-mx-xl sm:px-xl md:block"
            >
              <table className="w-full min-w-[560px] border-collapse text-left font-body text-body-md">
                <thead>
                  <tr className="border-b border-light-outline-variant bg-light-surface font-label text-label-md uppercase tracking-wide text-light-on-surface-muted">
                    <th
                      scope="col"
                      className="rounded-l-sm px-lg py-md font-medium"
                    >
                      Product
                    </th>
                    <th
                      scope="col"
                      className="whitespace-nowrap px-lg py-md text-right font-medium"
                    >
                      In stock
                    </th>
                    <th
                      scope="col"
                      className="whitespace-nowrap px-lg py-md text-right font-medium"
                    >
                      Reorder level
                    </th>
                    <th
                      scope="col"
                      className="rounded-r-sm px-lg py-md font-medium"
                    >
                      Status
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {inventory.low_stock_products.map((item) => (
                    <tr
                      key={item.product_id}
                      className="border-b border-light-outline-variant transition-colors last:border-0 hover:bg-light-surface/60"
                    >
                      <td className="px-lg py-md">
                        <Link
                          href={`/products/${item.product_id}`}
                          className="rounded-xs font-title text-title-sm text-light-on-surface hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          {item.product_name}
                        </Link>
                      </td>
                      <td className="whitespace-nowrap px-lg py-md text-right font-mono text-mono-sm text-light-on-surface">
                        {formatQuantity(item.on_hand_base_qty)}{" "}
                        {item.base_unit_symbol}
                      </td>
                      <td className="whitespace-nowrap px-lg py-md text-right font-mono text-mono-sm text-light-on-surface-muted">
                        {formatQuantity(item.reorder_level)}{" "}
                        {item.base_unit_symbol}
                      </td>
                      <td className="px-lg py-md">
                        <span className="inline-flex items-center gap-xs whitespace-nowrap rounded-full bg-kpi-low-stock px-sm py-xs font-label text-label-sm text-white">
                          <span
                            className="h-1.5 w-1.5 rounded-full bg-white"
                            aria-hidden="true"
                          />
                          Low stock
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </SectionCard>

      <footer className="flex min-w-0 flex-col gap-xs rounded-lg border border-light-outline-variant bg-light-surface-card px-md py-md font-body text-body-sm text-light-on-surface-muted sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:gap-sm sm:px-lg">
        <p className="inline-flex min-w-0 flex-wrap items-center gap-xs">
          <span
            className="material-symbols-outlined text-[16px]"
            aria-hidden="true"
          >
            date_range
          </span>
          <span className="min-w-0 break-words">
            Reporting period:{" "}
            <span className="font-medium text-light-on-surface">
              {periodRangeLabel}
            </span>{" "}
            ({period.timezone})
          </span>
        </p>
        <p className="min-w-0 break-words">
          Generated {formatDateTime(summary.generated_at)} · Currency{" "}
          {period.currency}
        </p>
      </footer>
    </>
  );
}
