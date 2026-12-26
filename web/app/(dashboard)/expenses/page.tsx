import { ActionDialog } from "@/components/action-dialog";
import { apiFetch } from "@/lib/api";
import { createExpenseAction, createExpenseCategoryAction } from "@/lib/actions/forms";
import { formatMoney } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Expenses · Smart Retail Management" };

type Expense = {
  id: string;
  category_name: string;
  amount: string;
  description: string | null;
  spent_at: string;
  recorded_by_name: string | null;
};

type ExpenseSummary = {
  expense_count: number;
  total_amount: string;
  by_category?: { category_id: string; category_name: string; expense_count: number; total_amount: string }[];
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

export default async function ExpensesPage() {
  const [expenseData, summary, categories] = await Promise.all([
    apiFetch<{ items: Expense[]; total: number }>("/expenses?limit=50"),
    apiFetch<ExpenseSummary>("/expenses/summary"),
    apiFetch<{ id: string; name: string }[]>("/expense-categories").catch(() => []),
  ]);
  const expenses = expenseData.items ?? [];

  return (
    <>
      <section className="grid grid-cols-1 md:grid-cols-3 gap-lg">
        <article className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm">
          <h2 className="font-body text-label-md text-light-on-surface-muted">Total expenses</h2>
          <p className="font-headline text-headline-md text-light-on-surface mt-sm">
            {formatMoney(summary.total_amount)}
          </p>
          <p className="font-body text-body-sm text-light-on-surface-muted mt-xs">
            {summary.expense_count} recorded expenses
          </p>
        </article>
        {(summary.by_category ?? []).slice(0, 2).map((category) => (
          <article
            key={category.category_id}
            className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm"
          >
            <h2 className="font-body text-label-md text-light-on-surface-muted">
              {category.category_name}
            </h2>
            <p className="font-headline text-headline-md text-light-on-surface mt-sm">
              {formatMoney(category.total_amount)}
            </p>
            <p className="font-body text-body-sm text-light-on-surface-muted mt-xs">
              {category.expense_count} entries
            </p>
          </article>
        ))}
      </section>

      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
        <header className="flex flex-wrap items-center justify-between gap-md px-lg py-md border-b border-light-outline-variant">
          <div>
            <h1 className="font-headline text-headline-sm text-light-on-surface mr-auto">Recent expenses</h1>
          </div>
          <div className="flex items-center gap-sm">
            <button
              type="button"
              onClick={() =>
                exportToCSV(
                  expenses.map((expense) => ({
                    Date: expense.spent_at,
                    Category: expense.category_name,
                    Description: expense.description ?? "—",
                    "Recorded by": expense.recorded_by_name ?? "—",
                    "Amount (TZS)": expense.amount,
                  })),
                  "expenses.csv",
                )
              }
              className="inline-flex items-center gap-xs rounded-sm border border-light-outline-variant bg-light-surface px-md py-sm font-label text-label-md text-light-on-surface hover:bg-light-surface-muted"
            >
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                download
              </span>
              Export CSV
            </button>
            <ActionDialog
              title="Add expense"
              triggerLabel="Add expense"
              action={createExpenseAction}
              submitLabel="Save expense"
              fields={[
                {
                  kind: "select",
                  name: "category_id",
                  label: "Category",
                  required: true,
                  options: categories.map((category) => ({
                    value: category.id,
                    label: category.name,
                  })),
                },
                {
                  name: "amount",
                  label: "Amount (TZS) *",
                  type: "number",
                  required: true,
                  min: "0",
                  step: "0.01",
                },
                { kind: "textarea", name: "description", label: "Description *", required: true },
                { name: "spent_at", label: "Date", type: "date" },
              ]}
            />
            <ActionDialog
              title="Add expense category"
              triggerLabel="Add category"
              triggerClass="inline-flex items-center gap-xs rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
              action={createExpenseCategoryAction}
              submitLabel="Create category"
              fields={[
                { name: "name", label: "Category name *", required: true },
                { kind: "textarea", name: "description", label: "Description" },
              ]}
            />
          </div>
        </header>
        {expenses.length === 0 ? (
          <div className="p-xl flex flex-col items-center gap-sm text-center">
            <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
              receipt_long
            </span>
            <h2 className="font-headline text-headline-sm text-light-on-surface">No expenses yet</h2>
            <p className="font-body text-body-md text-light-on-surface-muted">
              Operating expenses recorded from the app or API appear here.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left font-body text-body-md">
              <thead>
                <tr className="bg-light-surface text-light-on-surface-muted font-label text-label-md">
                  <th className="px-lg py-sm">Date</th>
                  <th className="px-lg py-sm">Category</th>
                  <th className="px-lg py-sm">Description</th>
                  <th className="px-lg py-sm">Recorded by</th>
                  <th className="px-lg py-sm text-right">Amount (TZS)</th>
                </tr>
              </thead>
              <tbody>
                {expenses.map((expense) => (
                  <tr key={expense.id} className="border-t border-light-outline-variant">
                    <td className="px-lg py-sm">{expense.spent_at}</td>
                    <td className="px-lg py-sm">
                      <span className="px-sm py-xs rounded-full bg-neutral-container text-on-neutral-container font-label text-label-sm">
                        {expense.category_name}
                      </span>
                    </td>
                    <td className="px-lg py-sm">{expense.description ?? "—"}</td>
                    <td className="px-lg py-sm">{expense.recorded_by_name ?? "—"}</td>
                    <td className="px-lg py-sm text-right font-mono text-mono-sm">
                      {formatMoney(expense.amount)}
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
