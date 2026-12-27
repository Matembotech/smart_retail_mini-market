import { ActionDialog } from "@/components/action-dialog";
import { apiFetch } from "@/lib/api";
import type { Product } from "@/lib/api-types";
import { adjustStockAction } from "@/lib/actions/forms";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Inventory · Smart Retail Management" };

type Balance = {
  product_id: string;
  product: { id: string; name: string; base_unit: { symbol: string } | null };
  on_hand_base_qty: string;
  reorder_level: string;
  is_low_stock: boolean;
  updated_at: string | null;
};

type InventoryList = { items: Balance[]; total: number; limit: number; offset: number };

export default async function InventoryPage() {
  const [data, products] = await Promise.all([
    apiFetch<InventoryList>("/inventory?limit=100"),
    apiFetch<Product[]>("/products?limit=200").catch(() => [] as Product[]),
  ]);
  const lowStock = data.items.filter((item) => item.is_low_stock).length;
  const productOptions =
    products.length > 0
      ? products.map((product) => ({
          value: product.id,
          label: product.name,
        }))
      : data.items.map((item) => ({
          value: item.product_id,
          label: item.product?.name ?? item.product_id,
        }));

  return (
    <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-md px-lg py-md border-b border-light-outline-variant">
        <h1 className="font-headline text-headline-sm text-light-on-surface">Stock balances</h1>
        <div className="flex items-center gap-sm">
          <span className="px-md py-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-md">
            {lowStock} low-stock items
          </span>
          <span className="font-body text-body-sm text-light-on-surface-muted">
            {data.total} products tracked
          </span>
          <ActionDialog
            title="Adjust stock"
            triggerLabel="Adjust stock"
            action={adjustStockAction}
            submitLabel="Adjust stock"
            fields={[
              {
                kind: "select",
                name: "product_id",
                label: "Product",
                required: true,
                options: productOptions,
              },
              {
                name: "quantity_delta",
                label: "Quantity change",
                type: "number",
                step: "any",
                placeholder: "e.g. -2 or 10",
              },
              {
                name: "reorder_level",
                label: "New reorder level",
                type: "number",
                min: "0",
              },
              {
                kind: "textarea",
                name: "reason",
                label: "Reason *",
                required: true,
                placeholder: "Why is the stock changing? Recorded in the audit trail.",
              },
              {
                name: "password",
                label: "Your password *",
                type: "password",
                required: true,
                placeholder: "Re-authenticate to authorise",
              },
            ]}
          />
        </div>
      </header>

      {data.items.length === 0 ? (
        <div className="p-xl flex flex-col items-center gap-sm text-center">
          <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
            warehouse
          </span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">No stock yet</h2>
          <p className="font-body text-body-md text-light-on-surface-muted">
            Stock appears here after products are received or adjusted.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left font-body text-body-md">
            <thead>
              <tr className="bg-light-surface text-light-on-surface-muted font-label text-label-md">
                <th className="px-lg py-sm">Product</th>
                <th className="px-lg py-sm">On hand</th>
                <th className="px-lg py-sm">Reorder level</th>
                <th className="px-lg py-sm">Status</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => (
                <tr
                  key={item.product_id}
                  className={`border-t border-light-outline-variant ${item.is_low_stock ? "bg-warning-container/40" : ""}`}
                >
                  <td className="px-lg py-sm">{item.product?.name ?? item.product_id}</td>
                  <td className="px-lg py-sm font-mono text-mono-sm">
                    {item.on_hand_base_qty} {item.product?.base_unit?.symbol ?? ""}
                  </td>
                  <td className="px-lg py-sm font-mono text-mono-sm">{item.reorder_level}</td>
                  <td className="px-lg py-sm">
                    <span
                      className={`px-sm py-xs rounded-full font-label text-label-sm ${
                        item.is_low_stock
                          ? "bg-warning-container text-on-warning-container"
                          : "bg-success-container text-on-success-container"
                      }`}
                    >
                      {item.is_low_stock ? "Low stock" : "In stock"}
                    </span>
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
