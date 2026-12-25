import Link from "next/link";
import { notFound } from "next/navigation";

import { ReceiveForm } from "@/components/purchases/receive-form";
import { ApiError, apiFetch } from "@/lib/api";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Purchase order · Smart Retail Management" };

type PurchaseItem = {
  id: string;
  product_name: string;
  unit_symbol: string;
  quantity: string;
  received_quantity: string;
  remaining_quantity: string;
  unit_cost: string;
  line_total: string;
};

type PurchaseReceipt = {
  id: string;
  note: string | null;
  created_at: string;
  items: {
    id: string;
    quantity: string;
    base_quantity: string;
    unit_cost: string;
  }[];
};

type PurchaseDetail = {
  id: string;
  purchase_number: string;
  supplier_name: string;
  status: string;
  notes: string | null;
  total_cost: string;
  created_at: string;
  items: PurchaseItem[];
  receipts?: PurchaseReceipt[];
};

const statusTone: Record<string, string> = {
  draft: "bg-neutral-container text-on-neutral-container",
  partially_received: "bg-primary-container text-on-primary-container",
  received: "bg-success-container text-on-success-container",
  cancelled: "bg-error-container text-on-error-container",
};

export default async function PurchaseDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  let purchase: PurchaseDetail;
  try {
    purchase = await apiFetch<PurchaseDetail>(`/purchases/${id}`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  }

  const items = purchase.items ?? [];
  const receipts = purchase.receipts ?? [];
  const canReceive =
    purchase.status !== "cancelled" &&
    items.some((item) => Number(item.remaining_quantity) > 0);

  return (
    <>
      <div className="flex items-center gap-sm">
        <Link
          href="/purchases"
          className="inline-flex items-center gap-xs font-label text-label-md text-light-on-surface-muted hover:text-light-on-surface"
        >
          <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
            arrow_back
          </span>
          Purchase orders
        </Link>
      </div>

      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-wrap items-start justify-between gap-md">
        <div>
          <h1 className="font-headline text-headline-md text-light-on-surface">
            {purchase.purchase_number}
          </h1>
          <p className="font-body text-body-sm text-light-on-surface-muted">
            {purchase.supplier_name} · ordered {formatDate(purchase.created_at)}
            {purchase.notes ? ` · ${purchase.notes}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-md">
          <span
            className={`px-sm py-xs rounded-full font-label text-label-sm capitalize ${
              statusTone[purchase.status] ?? "bg-neutral-container text-on-neutral-container"
            }`}
          >
            {purchase.status.replace(/_/g, " ")}
          </span>
          <p className="font-mono text-mono-lg text-light-on-surface">
            {formatMoney(purchase.total_cost)}
          </p>
        </div>
      </section>

      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
        <header className="px-lg py-md border-b border-light-outline-variant">
          <h2 className="font-headline text-headline-sm text-light-on-surface">Items</h2>
        </header>
        <div className="overflow-x-auto">
          <table className="w-full text-left font-body text-body-md">
            <thead>
              <tr className="bg-light-surface text-light-on-surface-muted font-label text-label-md">
                <th className="px-lg py-sm">Product</th>
                <th className="px-lg py-sm">Ordered</th>
                <th className="px-lg py-sm">Received</th>
                <th className="px-lg py-sm">Remaining</th>
                <th className="px-lg py-sm text-right">Unit cost</th>
                <th className="px-lg py-sm text-right">Line total</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id} className="border-t border-light-outline-variant">
                  <td className="px-lg py-sm">{item.product_name}</td>
                  <td className="px-lg py-sm font-mono text-mono-sm">
                    {item.quantity} {item.unit_symbol}
                  </td>
                  <td className="px-lg py-sm font-mono text-mono-sm">{item.received_quantity}</td>
                  <td className="px-lg py-sm font-mono text-mono-sm">{item.remaining_quantity}</td>
                  <td className="px-lg py-sm text-right font-mono text-mono-sm">
                    {formatMoney(item.unit_cost)}
                  </td>
                  <td className="px-lg py-sm text-right font-mono text-mono-sm">
                    {formatMoney(item.line_total)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {canReceive ? (
        <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
          <div>
            <h2 className="font-headline text-headline-sm text-light-on-surface">Receive goods</h2>
            <p className="font-body text-body-sm text-light-on-surface-muted">
              Received quantities are converted to base units and update stock and average cost.
            </p>
          </div>
          <ReceiveForm
            purchaseId={purchase.id}
            items={items.map((item) => ({
              id: item.id,
              productName: item.product_name,
              unitSymbol: item.unit_symbol,
              remaining: item.remaining_quantity,
            }))}
          />
        </section>
      ) : purchase.status === "received" ? (
        <section className="rounded-lg border border-light-outline-variant bg-success-container px-xl py-lg shadow-sm">
          <p className="flex items-center gap-sm font-body text-body-md text-on-success-container">
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              check_circle
            </span>
            Goods received in full. Stock levels and average costs have been updated.
          </p>
        </section>
      ) : null}

      {receipts.length > 0 ? (
        <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
          <header className="px-lg py-md border-b border-light-outline-variant">
            <h2 className="font-headline text-headline-sm text-light-on-surface">
              Goods receipts
            </h2>
          </header>
          <ul className="divide-y divide-light-outline-variant">
            {receipts.map((receipt, index) => (
              <li key={receipt.id} className="px-lg py-md flex flex-col gap-xs">
                <div className="flex flex-wrap items-center justify-between gap-sm">
                  <p className="font-body text-body-md text-light-on-surface">
                    Receipt {index + 1} ·{" "}
                    {receipt.items
                      .map((item) => `${item.quantity} received`)
                      .join(", ")}
                  </p>
                  <p className="font-body text-body-sm text-light-on-surface-muted">
                    {formatDateTime(receipt.created_at)}
                  </p>
                </div>
                {receipt.note ? (
                  <p className="font-body text-body-sm text-light-on-surface-muted">
                    {receipt.note}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </>
  );
}
