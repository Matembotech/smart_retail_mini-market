import { BarChart, type Bar } from "@/components/bar-chart";
import type { PaymentMethodSummary } from "@/lib/dashboard-types";
import { formatCompactMoney, formatMoney } from "@/lib/format";

const PAYMENT_METHOD_META: Record<string, { label: string; color: string }> = {
  cash: { label: "Cash", color: "#1D4ED8" },
  mpesa: { label: "M-Pesa", color: "#047857" },
  mixx_by_yas: { label: "Mixx by Yas", color: "#B91C1C" },
  airtel_money: { label: "Airtel Money", color: "#C2410C" },
  halo_pesa: { label: "HaloPesa", color: "#6D28D9" },
  bank_card: { label: "Bank cards", color: "#0E7490" },
};

const FALLBACK_COLORS = [
  "#1D4ED8",
  "#047857",
  "#B91C1C",
  "#C2410C",
  "#6D28D9",
  "#0E7490",
];

type StatusSlice = {
  status: string;
  count: number;
  amount: number;
};

type MethodGroup = {
  method: string;
  label: string;
  color: string;
  statuses: StatusSlice[];
  confirmedCount: number;
  confirmedAmount: number;
  totalCount: number;
  totalAmount: number;
};

function toNumber(value: string | number | null | undefined): number {
  if (value === null || value === undefined || value === "") return 0;
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function humanize(value: string): string {
  return value
    .split(/[_\s-]+/)
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(" ");
}

function formatStatus(status: string): string {
  const normalized = status.trim().toLowerCase();
  const known: Record<string, string> = {
    confirmed: "Confirmed",
    pending: "Pending",
    failed: "Failed",
    expired: "Expired",
    reversed: "Reversed",
  };
  return known[normalized] ?? humanize(status);
}

function groupPayments(payments: PaymentMethodSummary[]): MethodGroup[] {
  const usedColors = new Set(
    Object.values(PAYMENT_METHOD_META).map((meta) => meta.color),
  );
  const groups = new Map<string, MethodGroup>();

  for (const payment of payments) {
    const method = (payment.method || "unknown").trim() || "unknown";
    let group = groups.get(method);
    if (!group) {
      const meta = PAYMENT_METHOD_META[method.toLowerCase()];
      let color = meta?.color;
      if (!color) {
        color =
          FALLBACK_COLORS.find((candidate) => !usedColors.has(candidate)) ??
          FALLBACK_COLORS[groups.size % FALLBACK_COLORS.length]!;
        usedColors.add(color);
      }
      group = {
        method,
        label: meta?.label ?? humanize(method),
        color,
        statuses: [],
        confirmedCount: 0,
        confirmedAmount: 0,
        totalCount: 0,
        totalAmount: 0,
      };
      groups.set(method, group);
    }

    const status = (payment.status || "unknown").trim().toLowerCase();
    const amount = toNumber(payment.total_amount);
    const count = Number.isFinite(payment.transaction_count)
      ? Math.max(0, payment.transaction_count)
      : 0;

    group.statuses.push({ status, count, amount });
    group.totalCount += count;
    group.totalAmount += amount;
    if (status === "confirmed") {
      group.confirmedCount += count;
      group.confirmedAmount += amount;
    }
  }

  return [...groups.values()].sort(
    (a, b) =>
      b.confirmedAmount - a.confirmedAmount ||
      b.totalAmount - a.totalAmount ||
      a.label.localeCompare(b.label),
  );
}

/**
 * Secondary analytics chart: payments grouped by method, using the live
 * `summary.payments_by_method` rows. Confirmed payments are charted as
 * collected money; pending/failed/expired/reversed rows are called out
 * underneath so statuses are never silently merged.
 */
export function PaymentsByMethod({
  payments,
}: {
  payments: PaymentMethodSummary[];
}) {
  if (!payments || payments.length === 0) {
    return (
      <div
        role="status"
        className="flex min-h-56 w-full min-w-0 flex-1 flex-col items-center justify-center gap-sm rounded-lg border border-dashed border-light-outline-variant bg-light-surface px-lg py-xl text-center"
      >
        <span
          className="material-symbols-outlined shrink-0 text-[36px] text-light-on-surface-muted"
          aria-hidden="true"
        >
          payments
        </span>
        <h3 className="break-words font-headline text-title-md text-light-on-surface">
          No payments recorded
        </h3>
        <p className="mx-auto w-full max-w-[24rem] break-words font-body text-body-md text-light-on-surface-muted">
          Payments taken during the selected period will be grouped by method
          here.
        </p>
      </div>
    );
  }

  const groups = groupPayments(payments);
  const confirmedGroups = groups.filter(
    (group) => group.confirmedCount > 0 || group.confirmedAmount > 0,
  );
  const hasConfirmed = confirmedGroups.length > 0;
  const plottedGroups = hasConfirmed
    ? confirmedGroups
    : groups.filter((group) => group.totalCount > 0 || group.totalAmount > 0);

  if (plottedGroups.length === 0) {
    return (
      <div
        role="status"
        className="flex min-h-56 w-full min-w-0 flex-1 flex-col items-center justify-center gap-sm rounded-lg border border-dashed border-light-outline-variant bg-light-surface px-lg py-xl text-center"
      >
        <span
          className="material-symbols-outlined shrink-0 text-[36px] text-light-on-surface-muted"
          aria-hidden="true"
        >
          payments
        </span>
        <h3 className="break-words font-headline text-title-md text-light-on-surface">
          No payment amounts to chart
        </h3>
        <p className="mx-auto w-full max-w-[24rem] break-words font-body text-body-md text-light-on-surface-muted">
          Payment entries exist for this period, but none have a recorded
          amount.
        </p>
      </div>
    );
  }

  const bars: Bar[] = plottedGroups.map((group) => {
    const value = hasConfirmed ? group.confirmedAmount : group.totalAmount;
    const count = hasConfirmed ? group.confirmedCount : group.totalCount;
    return {
      label: group.label,
      value,
      color: group.color,
      valueLabel: formatCompactMoney(value),
      tooltip: `${group.label}: ${formatMoney(value)} · ${count} ${
        count === 1 ? "payment" : "payments"
      }`,
    };
  });

  const otherSlices = groups.flatMap((group) =>
    group.statuses
      .filter(
        (slice) =>
          slice.status !== "confirmed" &&
          (slice.count > 0 || slice.amount > 0),
      )
      .map((slice) => ({
        ...slice,
        methodLabel: group.label,
        color: group.color,
      })),
  );

  const plottedTotal = plottedGroups.reduce(
    (sum, group) =>
      sum + (hasConfirmed ? group.confirmedAmount : group.totalAmount),
    0,
  );
  const plottedCount = plottedGroups.reduce(
    (sum, group) =>
      sum + (hasConfirmed ? group.confirmedCount : group.totalCount),
    0,
  );

  return (
    <div className="flex w-full min-w-0 flex-col gap-md">
      <div className="flex min-w-0 flex-wrap items-baseline justify-between gap-x-md gap-y-xs">
        <p className="min-w-0 break-words font-body text-body-sm text-light-on-surface-muted">
          {hasConfirmed
            ? "Confirmed payments collected"
            : "All recorded payment attempts"}
          {" · "}
          {plottedCount} {plottedCount === 1 ? "payment" : "payments"}
        </p>
        <p className="min-w-0 break-words font-mono text-mono-md text-light-on-surface">
          {formatMoney(plottedTotal)}
        </p>
      </div>

      {!hasConfirmed ? (
        <p className="break-words rounded-md border border-warning/30 bg-warning-container px-md py-sm font-body text-body-sm text-on-warning-container">
          No confirmed payments for this period yet — the chart shows all
          recorded payment attempts.
        </p>
      ) : null}

      <BarChart bars={bars} height={224} barColor="#1D4ED8" />

      {otherSlices.length > 0 ? (
        <div className="min-w-0 rounded-md border border-light-outline-variant bg-light-surface p-md">
          <p className="break-words font-label text-label-md text-light-on-surface">
            Payment status details
          </p>
          <ul className="mt-xs flex min-w-0 flex-wrap gap-x-lg gap-y-sm font-body text-body-sm text-light-on-surface-muted">
            {otherSlices.map((slice) => (
              <li
                key={`${slice.methodLabel}-${slice.status}`}
                className="flex min-w-0 max-w-full items-start gap-xs"
              >
                <span
                  className="mt-1.5 h-2 w-2 shrink-0 rounded-full"
                  style={{ backgroundColor: slice.color }}
                  aria-hidden="true"
                />
                <span className="min-w-0 break-words">
                  {slice.methodLabel} · {formatStatus(slice.status)} ·{" "}
                  {slice.count}{" "}
                  {slice.count === 1 ? "payment" : "payments"} ·{" "}
                  <span className="font-mono text-mono-sm text-light-on-surface">
                    {formatMoney(slice.amount)}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
