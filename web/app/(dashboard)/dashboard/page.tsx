import Link from "next/link";

import { BarChart } from "@/components/bar-chart";
import { apiFetch } from "@/lib/api";
import { formatDateTime, formatMoney } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Dashboard · Smart Retail Management" };

type Summary = {
  period: { start_date: string; end_date: string; timezone: string; currency: string };
  sales: {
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
  };
  payments_by_method: { method: string; status: string; transaction_count: number; total_amount: string }[];
  inventory: {
    product_count: number;
    total_base_quantity: string;
    total_stock_value: string;
    low_stock_count: number;
    low_stock_products: {
      product_id: string;
      product_name: string;
      base_unit_symbol: string;
      on_hand_base_qty: string;
      reorder_level: string;
    }[];
  };
  purchases: { purchase_count: number; total_cost: string };
  expenses: { expense_count: number; total_amount: string };
  sync: { pending: number; synced: number; conflict: number; failed: number };
  generated_at: string;
};

function Kpi({
  label,
  value,
  hint,
  icon,
  tone = "text-primary",
}: {
  label: string;
  value: string;
  hint?: string;
  icon: string;
  tone?: string;
}) {
  return (
    <article className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-md">
      <header className="flex items-center justify-between gap-sm">
        <h2 className="font-body text-label-md text-light-on-surface-muted">{label}</h2>
        <span className={`material-symbols-outlined text-[20px] ${tone}`} aria-hidden="true">
          {icon}
        </span>
      </header>
      <p className="font-headline text-headline-md text-light-on-surface">{value}</p>
      {hint ? <p className="font-body text-body-sm text-light-on-surface-muted">{hint}</p> : null}
    </article>
  );
}

function SectionCard({
  title,
  subtitle,
  children,
  action,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
      <header className="flex items-start justify-between gap-md">
        <div>
          <h2 className="font-headline text-headline-sm text-light-on-surface">{title}</h2>
          {subtitle ? (
            <p className="font-body text-body-sm text-light-on-surface-muted">{subtitle}</p>
          ) : null}
        </div>
        {action}
      </header>
      {children}
    </section>
  );
}

export default async function DashboardPage() {
  const summary = await apiFetch<Summary>("/dashboard/summary");
  const { sales, inventory, sync, purchases, expenses, period } = summary;

  return (
    <>
      <section aria-label="Key performance metrics" className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-lg">
        <Kpi
          label="Net sales"
          value={formatMoney(sales.net_sales)}
          hint={`${sales.completed_transactions} completed sales · avg ${formatMoney(sales.average_transaction_value)}`}
          icon="payments"
        />
        <Kpi
          label="Gross margin (est.)"
          value={formatMoney(sales.estimated_gross_margin)}
          hint={`COGS ${formatMoney(sales.cost_of_goods_sold)}`}
          icon="trending_up"
          tone="text-success"
        />
        <Kpi
          label="Low-stock items"
          value={`${inventory.low_stock_count} SKUs`}
          hint={`${inventory.product_count} products · stock value ${formatMoney(inventory.total_stock_value)}`}
          icon="warning"
          tone="text-warning"
        />
        <Kpi
          label="Sync conflicts"
          value={`${sync.conflict} conflicts`}
          hint={`${sync.pending} pending · ${sync.failed} failed · ${sync.synced} synced`}
          icon="sync"
          tone="text-accent"
        />
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-lg">
        <div className="xl:col-span-2 flex flex-col gap-lg">
          <SectionCard
            title="Sales this period"
            subtitle={`${period.start_date} → ${period.end_date} · ${period.timezone}`}
          >
            <dl className="grid grid-cols-2 md:grid-cols-3 gap-md font-body text-body-md">
              {[
                ["Gross sales", formatMoney(sales.gross_sales)],
                ["Discounts", formatMoney(sales.discounts_total)],
                ["Refunds", formatMoney(sales.refunds_total)],
                ["Voided", formatMoney(sales.voided_total)],
                ["Net sales", formatMoney(sales.net_sales)],
                ["Transactions", `${sales.total_transactions} (${sales.draft_transactions} drafts)`],
              ].map(([label, value]) => (
                <div key={label} className="rounded-sm bg-light-surface px-md py-sm">
                  <dt className="text-label-md text-light-on-surface-muted">{label}</dt>
                  <dd className="font-mono text-mono-md text-light-on-surface">{value}</dd>
                </div>
              ))}
            </dl>
          </SectionCard>

          <SectionCard
            title="Low-stock alerts"
            subtitle="Items at or below reorder threshold"
            action={
              <Link href="/inventory" className="font-label text-label-md text-primary hover:underline">
                View inventory
              </Link>
            }
          >
            {inventory.low_stock_products.length === 0 ? (
              <p className="font-body text-body-md text-light-on-surface-muted">
                Every product is above its reorder level.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left font-body text-body-md">
                  <thead>
                    <tr className="border-b border-light-outline-variant text-light-on-surface-muted font-label text-label-md">
                      <th className="py-sm pr-md">Product</th>
                      <th className="py-sm pr-md">In stock</th>
                      <th className="py-sm pr-md">Reorder level</th>
                      <th className="py-sm">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {inventory.low_stock_products.map((item) => (
                      <tr key={item.product_id} className="border-b border-light-outline-variant last:border-0">
                        <td className="py-sm pr-md">{item.product_name}</td>
                        <td className="py-sm pr-md font-mono text-mono-sm">
                          {item.on_hand_base_qty} {item.base_unit_symbol}
                        </td>
                        <td className="py-sm pr-md font-mono text-mono-sm">
                          {item.reorder_level} {item.base_unit_symbol}
                        </td>
                        <td className="py-sm">
                          <span className="px-sm py-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-sm">
                            Low stock
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SectionCard>
        </div>

        <div className="flex flex-col gap-lg">
          <SectionCard title="Payments by method">
            {summary.payments_by_method.length === 0 ? (
              <p className="font-body text-body-sm text-light-on-surface-muted">No payments yet.</p>
            ) : (
              <ul className="flex flex-col gap-sm">
                {summary.payments_by_method.map((payment) => (
                  <li
                    key={`${payment.method}-${payment.status}`}
                    className="flex items-center justify-between gap-sm font-body text-body-md"
                  >
                    <span className="capitalize">
                      {payment.method.replace(/_/g, " ")}
                      <span className="text-light-on-surface-muted"> · {payment.transaction_count}</span>
                    </span>
                    <span className="font-mono text-mono-sm">{formatMoney(payment.total_amount)}</span>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>

          <SectionCard title="Purchases & expenses">
            <dl className="flex flex-col gap-sm font-body text-body-md">
              <div className="flex items-center justify-between">
                <dt className="text-light-on-surface-muted">Purchase orders</dt>
                <dd className="font-mono text-mono-sm">{purchases.purchase_count}</dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-light-on-surface-muted">Purchase cost</dt>
                <dd className="font-mono text-mono-sm">{formatMoney(purchases.total_cost)}</dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-light-on-surface-muted">Expenses ({expenses.expense_count})</dt>
                <dd className="font-mono text-mono-sm">{formatMoney(expenses.total_amount)}</dd>
              </div>
            </dl>
          </SectionCard>

          <p className="font-body text-body-sm text-light-on-surface-muted">
            Generated {formatDateTime(summary.generated_at)} · {period.currency}
          </p>
        </div>
      </div>

      {/* Charts section */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-lg">
        <SectionCard
          title="Payments by method"
          subtitle="Distribution of completed transactions"
        >
          <div className="flex items-end gap-md h-48">
            {summary.payments_by_method.map((payment, i) => {
              const amount = Number(payment.total_amount);
              const maxAmount = Math.max(
                1,
                ...summary.payments_by_method.map((p) => Number(p.total_amount)),
              );
              const barHeight = Math.max(6, (amount / maxAmount) * 200);
              return (
                <div
                  key={i}
                  className="flex flex-col items-end gap-xs"
                  style={{ flex: 1 }}
                >
                  <div
                    className="w-24 rounded-t-md bg-primary"
                    style={{ height: `${barHeight}px` }}
                  ></div>
                  <span className="font-label text-label-sm text-light-on-surface">
                    {payment.method.replace(/_/g, " ")}
                  </span>
                  <span className="font-mono text-mono-sm text-light-on-surface-muted">
                    {formatMoney(payment.total_amount)}
                  </span>
                </div>
              );
            })}
          </div>
        </SectionCard>

        <SectionCard title="Sales breakdown">
          <dl className="grid grid-cols-2 gap-md font-body text-body-md">
            <div className="rounded-sm bg-light-surface px-md py-sm">
              <dt className="text-label-md text-light-on-surface-muted">
                Gross sales
              </dt>
              <dd className="font-mono text-mono-md text-light-on-surface">
                {formatMoney(sales.gross_sales)}
              </dd>
            </div>
            <div className="rounded-sm bg-light-surface px-md py-sm">
              <dt className="text-label-md text-light-on-surface-muted">
                Discounts
              </dt>
              <dd className="font-mono text-mono-md text-light-on-surface">
                - {formatMoney(sales.discounts_total)}
              </dd>
            </div>
            <div className="rounded-sm bg-light-surface px-md py-sm">
              <dt className="text-label-md text-light-on-surface-muted">
                Refunds
              </dt>
              <dd className="font-mono text-mono-md text-light-on-surface">
                - {formatMoney(sales.refunds_total)}
              </dd>
            </div>
            <div className="rounded-sm bg-light-surface px-md py-sm">
              <dt className="text-label-md text-light-on-surface-muted">
                Voided
              </dt>
              <dd className="font-mono text-mono-md text-light-on-surface">
                - {formatMoney(sales.voided_total)}
              </dd>
            </div>
            <div className="rounded-sm bg-primary px-md py-sm">
              <dt className="text-label-md text-on-surface-muted">
                Net sales
              </dt>
              <dd className="font-mono text-mono-md text-on-primary">
                {formatMoney(sales.net_sales)}
              </dd>
            </div>
          </dl>
        </SectionCard>
      </section>
    </>
  );
}
