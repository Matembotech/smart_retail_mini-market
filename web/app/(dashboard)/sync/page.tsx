import { ActionDialog } from "@/components/action-dialog";
import { apiFetch } from "@/lib/api";
import { resolveSyncAction } from "@/lib/actions/forms";
import { formatDateTime } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Sync · Smart Retail Management" };

type SyncOperation = {
  id: string;
  client_transaction_id: string;
  device_id: string | null;
  status: string;
  conflict_reason: string | null;
  error_code: string | null;
  attempts: number;
  created_at: string;
  updated_at: string;
  synced_at: string | null;
};

const statusTone: Record<string, string> = {
  pending: "bg-warning-container text-on-warning-container",
  synced: "bg-success-container text-on-success-container",
  conflict: "bg-error-container text-on-error-container",
  failed: "bg-error-container text-on-error-container",
};

export default async function SyncPage() {
  const data = await apiFetch<{ items: SyncOperation[]; total: number }>("/sync/operations");
  const operations = data.items ?? [];
  const counts = operations.reduce<Record<string, number>>((acc, operation) => {
    acc[operation.status] = (acc[operation.status] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-md px-lg py-md border-b border-light-outline-variant">
        <h1 className="font-headline text-headline-sm text-light-on-surface">Sync &amp; conflicts</h1>
        <div className="flex items-center gap-sm">
          {(["pending", "conflict", "failed", "synced"] as const).map((status) => (
            <span
              key={status}
              className={`px-md py-xs rounded-full font-label text-label-md capitalize ${statusTone[status]}`}
            >
              {counts[status] ?? 0} {status}
            </span>
          ))}
        </div>
      </header>

      {operations.length === 0 ? (
        <div className="p-xl flex flex-col items-center gap-sm text-center">
          <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
            sync
          </span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">Everything is in sync</h2>
          <p className="font-body text-body-md text-light-on-surface-muted">
            Offline sales queued by the POS app are listed here while they wait to sync.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left font-body text-body-md">
            <thead>
              <tr className="bg-light-surface text-light-on-surface-muted font-label text-label-md">
                <th className="px-lg py-sm">Operation</th>
                <th className="px-lg py-sm">Device</th>
                <th className="px-lg py-sm">Timestamp</th>
                <th className="px-lg py-sm">Attempts</th>
                <th className="px-lg py-sm">Status</th>
                <th className="px-lg py-sm">Detail</th>
              </tr>
            </thead>
            <tbody>
              {operations.map((operation) => (
                <tr key={operation.id} className="border-t border-light-outline-variant">
                  <td className="px-lg py-sm font-mono text-mono-sm">
                    {operation.client_transaction_id}
                  </td>
                  <td className="px-lg py-sm">{operation.device_id ?? "—"}</td>
                  <td className="px-lg py-sm">{formatDateTime(operation.updated_at)}</td>
                  <td className="px-lg py-sm">{operation.attempts}</td>
                  <td className="px-lg py-sm">
                    <span
                      className={`px-sm py-xs rounded-full font-label text-label-sm capitalize ${statusTone[operation.status] ?? "bg-neutral-container text-on-neutral-container"}`}
                    >
                      {operation.status}
                    </span>
                  </td>
                  <td className="px-lg py-sm text-light-on-surface-muted">
                    <span className="inline-flex items-center gap-md">
                      {operation.conflict_reason ?? operation.error_code ?? "—"}
                      {operation.status === "conflict" ? (
                        <ActionDialog
                          title="Resolve conflict"
                          triggerLabel="Resolve"
                          triggerClass="font-label text-label-md text-primary hover:underline"
                          action={resolveSyncAction}
                          hidden={{ operation_id: operation.id }}
                          submitLabel="Resolve"
                          fields={[
                            {
                              kind: "select",
                              name: "action",
                              label: "Resolution",
                              required: true,
                              options: [
                                { value: "approve", label: "Approve the offline sale" },
                                { value: "reject", label: "Reject the offline sale" },
                              ],
                            },
                            {
                              kind: "textarea",
                              name: "reason",
                              label: "Reason *",
                              required: true,
                            },
                            {
                              kind: "checkbox",
                              name: "override_stock",
                              label: "Override stock differences",
                            },
                            {
                              name: "password",
                              label: "Your password *",
                              type: "password",
                              required: true,
                            },
                          ]}
                        />
                      ) : null}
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
