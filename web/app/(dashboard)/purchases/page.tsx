import Link from "next/link";

import { ActionDialog } from "@/components/action-dialog";
import { CreatePurchaseDialog } from "@/components/purchases/create-purchase-dialog";
import { apiFetch } from "@/lib/api";
import type { Product } from "@/lib/api-types";
import { cancelPurchaseAction } from "@/lib/actions/forms";
import { formatDate, formatMoney } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Purchases · Smart Retail Management" };

type Purchase = {
  id: string;
  purchase_number: string;
  supplier_name: string | null;
  status: string;
  total_cost: string;
  created_at: string;
};

type Supplier = {
  id: string;
  name: string;
  is_active: boolean;
};

const statusTone: Record<string, string> = {
  draft: "bg-neutral-container text-on-neutral-container",
  partially_received: "bg-primary-container text-on-primary-container",
  received: "bg-success-container text-on-success-container",
  cancelled: "bg-error-container text-on-error-container",
};

export default async function PurchasesPage() {
  const [data, suppliers, products] = await Promise.all([
    apiFetch<{ items: Purchase[]; total: number }>("/purchases"),
    apiFetch<Supplier[]>("/suppliers").catch(() => [] as Supplier[]),
    apiFetch<Product[]>("/products?limit=200&is_active=true").catch(
      () => [] as Product[],
    ),
  ]);
  const purchases = data.items ?? [];

  return (
    <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-md px-lg py-md border-b border-light-outline-variant">
        <div>
          <h1 className="font-headline text-headline-sm text-light-on-surface">
            Purchase orders
          </h1>
          <p className="font-body text-body-sm text-light-on-surface-muted">
            {purchases.length} orders
          </p>
        </div>
        <CreatePurchaseDialog
          suppliers={suppliers
            .filter((supplier) => supplier.is_active)
            .map((supplier) => ({ id: supplier.id, name: supplier.name }))}
          products={products.map((product) => ({
            id: product.id,
            name: product.name,
            baseUnit: product.base_unit?.symbol ?? "unit",
            costPrice: product.cost_price,
          }))}
        />
      </header>

      {purchases.length === 0 ? (
        <div className="p-xl flex flex-col items-center gap-sm text-center">
          <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
            shopping_cart
          </span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">No purchase orders yet</h2>
          <p className="font-body text-body-md text-light-on-surface-muted">
            Create a purchase order for a supplier, then receive the goods to update stock.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left font-body text-body-md">
            <thead>
              <tr className="bg-light-surface text-light-on-surface-muted font-label text-label-md">
                <th className="px-lg py-sm">PO number</th>
                <th className="px-lg py-sm">Supplier</th>
                <th className="px-lg py-sm">Date</th>
                <th className="px-lg py-sm">Status</th>
                <th className="px-lg py-sm text-right">Total (TZS)</th>
              </tr>
            </thead>
            <tbody>
              {purchases.map((purchase) => (
                <tr key={purchase.id} className="border-t border-light-outline-variant">
                  <td className="px-lg py-sm font-mono text-mono-sm">
                    <Link href={`/purchases/${purchase.id}`} className="text-primary hover:underline">
                      {purchase.purchase_number}
                    </Link>
                  </td>
                  <td className="px-lg py-sm">{purchase.supplier_name ?? "—"}</td>
                  <td className="px-lg py-sm">{formatDate(purchase.created_at)}</td>
                  <td className="px-lg py-sm">
                    <span className="inline-flex items-center gap-md">
                      <span
                        className={`px-sm py-xs rounded-full font-label text-label-sm capitalize ${
                          statusTone[purchase.status] ?? "bg-neutral-container text-on-neutral-container"
                        }`}
                      >
                        {purchase.status.replace(/_/g, " ")}
                      </span>
                      {purchase.status === "draft" ? (
                        <ActionDialog
                          title="Cancel purchase order"
                          triggerLabel="Cancel"
                          triggerClass="font-label text-label-md text-error hover:underline"
                          action={cancelPurchaseAction}
                          hidden={{ purchase_id: purchase.id }}
                          submitLabel="Cancel order"
                          fields={[]}
                        />
                      ) : null}
                    </span>
                  </td>
                  <td className="px-lg py-sm text-right font-mono text-mono-sm">
                    {formatMoney(purchase.total_cost)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
