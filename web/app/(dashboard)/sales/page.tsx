import { SaleActions } from "@/components/sales/sale-actions";
import { apiFetch } from "@/lib/api";
import { formatDateTime, formatMoney } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Sales · Smart Retail Management" };

type Sale = {
  id: string;
  sale_number: string;
  employee_name: string | null;
  status: string;
  source: string;
  grand_total: string;
  amount_paid: string;
  amount_due: string;
  created_at: string;
  completed_at: string | null;
  payments: { id: string; method?: string; status?: string; amount?: string }[];
};

type SaleList = { items: Sale[]; total: number; limit: number; offset: number };

const statusTone: Record<string, string> = {
  completed: "bg-success-container text-on-success-container",
  voided: "bg-error-container text-on-error-container",
  refunded: "bg-warning-container text-on-warning-container",
  draft: "bg-neutral-container text-on-neutral-container",
};

function exportToCSV(data: any[], filename: string) {
  if (data.length === 0) return;
  const headers = Object.keys(data[0]);
  const csv = [
    headers.join(","),
    ...data.map((row) =>
      headers
        .map((h) => {
          const val = row[h];
          const str = String(val ?? "");
          return str.includes(",") || str.includes('"') || str.includes("\n")
            ? `"${str.replace(/"/g, '""')}"`
            : str;
        })
        .join(","),
    ),
  ].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.setAttribute("href", url);
  link.setAttribute("download", filename);
  link.style.visibility = "hidden";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

export default async function SalesPage() {
  const data = await apiFetch<SaleList>("/sales?limit=50");

  return (
    <>
      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
        <header className="flex flex-wrap items-center justify-between gap-md px-lg py-md border-b border-light-outline-variant">
          <div>
            <h1 className="font-headline text-headline-sm text-light-on-surface">Sales</h1>
            <p className="font-body text-body-sm text-light-on-surface-muted">
              {data.total} sales · showing {data.items.length}
            </p>
          </div>
          <div className="flex items-center gap-sm">
            <button
              type="button"
              onClick={() =>
                exportToCSV(
                  data.items.map((sale) => ({
                    "Receipt no.": sale.sale_number,
                    Date: sale.completed_at ?? sale.created_at,
                    Cashier: sale.employee_name ?? "—",
                    Payment: sale.payments.length
                      ? sale.payments
                          .map((payment) => payment.method ?? "payment")
                          .join(", ")
                      : "—",
                    "Total (TZS)": sale.grand_total,
                    Status: sale.status,
                  })),
                  "sales.csv",
                )
              }
              className="inline-flex items-center gap-xs rounded-sm border border-light-outline-variant bg-light-surface px-md py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
            >
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                download
              </span>
              Export CSV
            </button>
          </div>
        </header>

        {data.items.length === 0 ? (
          <div className="p-xl flex flex-col items-center gap-sm text-center">
            <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
              point_of_sale
            </span>
            <h2 className="font-headline text-headline-sm text-light-on-surface">No sales yet</h2>
            <p className="font-body text-body-md text-light-on-surface-muted">
              Sales recorded on the POS app or synced from offline tills appear here.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left font-body text-body-md">
              <thead>
                <tr className="bg-light-surface text-light-on-surface-muted font-label text-label-md">
                  <th className="px-lg py-sm">Receipt no.</th>
                  <th className="px-lg py-sm">Date</th>
                  <th className="px-lg py-sm">Cashier</th>
                  <th className="px-lg py-sm">Payment</th>
                  <th className="px-lg py-sm text-right">Total (TZS)</th>
                  <th className="px-lg py-sm">Status</th>
                  <th className="px-lg py-sm text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((sale) => (
                  <tr key={sale.id} className="border-t border-light-outline-variant">
                    <td className="px-lg py-sm font-mono text-mono-sm">{sale.sale_number}</td>
                    <td className="px-lg py-sm">{formatDateTime(sale.completed_at ?? sale.created_at)}</td>
                    <td className="px-lg py-sm">{sale.employee_name ?? "—"}</td>
                    <td className="px-lg py-sm capitalize">
                      {sale.payments.length
                        ? sale.payments.map((payment) => payment.method ?? "payment").join(", ")
                        : "—"}
                    </td>
                    <td className="px-lg py-sm text-right font-mono text-mono-sm">
                      {formatMoney(sale.grand_total)}
                    </td>
                    <td className="px-lg py-sm">
                      <span className={`px-sm py-xs rounded-full font-label text-label-sm capitalize ${statusTone[sale.status] ?? "bg-neutral-container text-on-neutral-container"}`}>
                        {sale.status}
                      </span>
                    </td>
                    <td className="px-lg py-sm">
                      <SaleActions
                        sale={{
                          id: sale.id,
                          sale_number: sale.sale_number,
                          status: sale.status,
                          payments: sale.payments.map((payment) => ({
                            id: payment.id,
                            method: payment.method ?? "payment",
                            status: payment.status ?? "unknown",
                            amount: payment.amount ?? "0",
                          })),
                        }}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
