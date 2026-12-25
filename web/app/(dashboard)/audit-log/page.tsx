import { apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Audit log · Smart Retail Management" };

type AuditEntry = {
  id: string;
  actor_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  reason: string | null;
  created_at: string;
};

type AuditList = { items: AuditEntry[]; total: number; limit: number; offset: number };

export default async function AuditLogPage() {
  const data = await apiFetch<AuditList>("/audit-logs?limit=100");

  return (
    <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-md px-lg py-md border-b border-light-outline-variant">
        <h1 className="font-headline text-headline-sm text-light-on-surface">Audit log</h1>
        <p className="font-body text-body-sm text-light-on-surface-muted">
          {data.total} immutable events
        </p>
      </header>

      {data.items.length === 0 ? (
        <div className="p-xl flex flex-col items-center gap-sm text-center">
          <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
            history
          </span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">No audit events yet</h2>
          <p className="font-body text-body-md text-light-on-surface-muted">
            Sensitive actions (voids, refunds, stock adjustments, permission changes) appear here.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left font-body text-body-md">
            <thead>
              <tr className="bg-light-surface text-light-on-surface-muted font-label text-label-md">
                <th className="px-lg py-sm">Timestamp (EAT)</th>
                <th className="px-lg py-sm">Action</th>
                <th className="px-lg py-sm">Entity</th>
                <th className="px-lg py-sm">Reason</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((entry) => (
                <tr key={entry.id} className="border-t border-light-outline-variant">
                  <td className="px-lg py-sm">{formatDateTime(entry.created_at)}</td>
                  <td className="px-lg py-sm">
                    <span className="px-sm py-xs rounded-full bg-neutral-container text-on-neutral-container font-label text-label-sm">
                      {entry.action.replace(/_/g, " ")}
                    </span>
                  </td>
                  <td className="px-lg py-sm">
                    {entry.entity_type}
                    {entry.entity_id ? (
                      <span className="text-light-on-surface-muted"> · {entry.entity_id.slice(0, 8)}…</span>
                    ) : null}
                  </td>
                  <td className="px-lg py-sm text-light-on-surface-muted">{entry.reason ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
