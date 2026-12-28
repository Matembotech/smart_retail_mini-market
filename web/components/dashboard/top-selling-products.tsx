import Link from "next/link";

import type { TopSellingProduct } from "@/lib/dashboard-types";
import { formatMoney, formatQuantity } from "@/lib/format";

function toNumber(value: string | number | null | undefined): number {
  if (value === null || value === undefined || value === "") return 0;
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

/**
 * Ranked product performance list. The current backend does not expose
 * product-level analytics on `/dashboard/summary`, so when the optional field
 * is absent we show a clear unavailable state instead of inventing rankings.
 */
export function TopSellingProducts({
  products,
}: {
  products: TopSellingProduct[] | null | undefined;
}) {
  if (!Array.isArray(products)) {
    return (
      <div
        role="status"
        className="flex min-h-56 w-full min-w-0 flex-1 flex-col items-center justify-center gap-md rounded-lg border border-dashed border-light-outline-variant bg-light-surface px-lg py-xl text-center"
      >
        <span
          className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-primary-tint text-primary"
          aria-hidden="true"
        >
          <span className="material-symbols-outlined text-[26px]">
            leaderboard
          </span>
        </span>
        <div className="mx-auto w-full max-w-[28rem] min-w-0">
          <h3 className="break-words font-headline text-title-md text-light-on-surface">
            Product ranking unavailable
          </h3>
          <p className="mt-xs break-words font-body text-body-md text-light-on-surface-muted">
            Product-level sales analytics are not exposed by the reporting API
            yet. Once the backend returns top-selling products for the selected
            period, the ranked list will appear here.
          </p>
        </div>
      </div>
    );
  }

  if (products.length === 0) {
    return (
      <div
        role="status"
        className="flex min-h-56 w-full min-w-0 flex-1 flex-col items-center justify-center gap-sm rounded-lg border border-dashed border-light-outline-variant bg-light-surface px-lg py-xl text-center"
      >
        <span
          className="material-symbols-outlined shrink-0 text-[36px] text-light-on-surface-muted"
          aria-hidden="true"
        >
          leaderboard
        </span>
        <h3 className="break-words font-headline text-title-md text-light-on-surface">
          No product sales yet
        </h3>
        <p className="mx-auto w-full max-w-[24rem] break-words font-body text-body-md text-light-on-surface-muted">
          Completed sales in the selected period will be ranked here.
        </p>
      </div>
    );
  }

  const ranked = [...products]
    .filter((product) => Boolean(product.product_name))
    .sort(
      (a, b) =>
        toNumber(b.revenue) - toNumber(a.revenue) ||
        toNumber(b.quantity_sold) - toNumber(a.quantity_sold),
    )
    .slice(0, 10);

  if (ranked.length === 0) {
    return (
      <div
        role="status"
        className="flex min-h-56 w-full min-w-0 flex-1 flex-col items-center justify-center gap-sm rounded-lg border border-dashed border-light-outline-variant bg-light-surface px-lg py-xl text-center"
      >
        <span
          className="material-symbols-outlined shrink-0 text-[36px] text-light-on-surface-muted"
          aria-hidden="true"
        >
          leaderboard
        </span>
        <h3 className="break-words font-headline text-title-md text-light-on-surface">
          No product sales yet
        </h3>
        <p className="mx-auto w-full max-w-[24rem] break-words font-body text-body-md text-light-on-surface-muted">
          Completed sales in the selected period will be ranked here.
        </p>
      </div>
    );
  }

  const hasRevenue = ranked.some(
    (product) => product.revenue !== null && product.revenue !== undefined,
  );
  const maxMetric = Math.max(
    1,
    ...ranked.map((product) =>
      hasRevenue ? toNumber(product.revenue) : toNumber(product.quantity_sold),
    ),
  );

  return (
    <ol className="flex w-full min-w-0 flex-col gap-md">
      {ranked.map((product, index) => {
        const revenue = hasRevenue ? toNumber(product.revenue) : null;
        const quantity = toNumber(product.quantity_sold);
        const metric = revenue ?? quantity;
        const share = Math.max(2, Math.round((metric / maxMetric) * 100));
        const revenueLabel =
          product.revenue !== null && product.revenue !== undefined
            ? formatMoney(product.revenue)
            : null;
        const quantityLabel = `${formatQuantity(product.quantity_sold)} sold`;
        const rankLabel = `Rank ${index + 1}: ${product.product_name}, ${quantityLabel}${
          revenueLabel ? `, ${revenueLabel}` : ""
        }`;

        return (
          <li
            key={`${product.product_id}-${index}`}
            className="flex min-w-0 flex-col gap-xs"
          >
            <div className="flex min-w-0 items-start gap-md">
              <span
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full font-label text-label-md ${
                  index < 3
                    ? "bg-primary text-on-primary"
                    : "bg-light-surface-muted text-light-on-surface-muted"
                }`}
                aria-hidden="true"
              >
                {index + 1}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex min-w-0 flex-wrap items-baseline justify-between gap-x-md gap-y-xs">
                  <Link
                    href={`/products/${product.product_id}`}
                    className="line-clamp-2 min-w-0 break-words font-title text-title-sm text-light-on-surface hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    title={product.product_name}
                  >
                    {product.product_name}
                  </Link>
                  {revenueLabel ? (
                    <span className="shrink-0 break-words font-mono text-mono-sm text-light-on-surface">
                      {revenueLabel}
                    </span>
                  ) : null}
                </div>
                <p className="mt-0.5 break-words font-body text-body-sm text-light-on-surface-muted">
                  {quantityLabel}
                </p>
                <div
                  className="mt-xs h-2 w-full overflow-hidden rounded-full bg-light-surface-muted"
                  role="img"
                  aria-label={rankLabel}
                >
                  <div
                    className="h-full rounded-full bg-kpi-sales"
                    style={{ width: `${share}%` }}
                  />
                </div>
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
