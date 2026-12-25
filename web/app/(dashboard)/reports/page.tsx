import { ActionDialog } from "@/components/action-dialog";
import { apiFetch } from "@/lib/api";
import { generateReportAction, retryReportAction } from "@/lib/actions/forms";
import { formatDateTime } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Reports · Smart Retail Management" };

type Report = {
  id: string;
  period_year: number;
  period_month: number;
  period_label: string;
  status: string;
  delivery_status: string;
  generated_at: string | null;
  last_error: string | null;
  last_delivery_error: string | null;
};

type ReportList = { items: Report[]; total?: number };

export default async function ReportsPage() {
  const data = await apiFetch<ReportList>("/reports/monthly");
  const reports = data.items ?? [];

  return (
    <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-md px-lg py-md border-b border-light-outline-variant">
        <div>
          <h1 className="font-headline text-headline-sm text-light-on-surface">Monthly reports</h1>
          <p className="font-body text-body-sm text-light-on-surface-muted">
            Generated automatically on the 1st of each month (Africa/Dar_es_Salaam)
          </p>
        </div>
        <div className="flex items-center gap-md">
          <span className="px-md py-xs rounded-full bg-primary-container text-on-primary-container font-label text-label-md">
            {reports.length} reports
          </span>
          <ActionDialog
            title="Generate monthly report"
            triggerLabel="Generate report"
            action={generateReportAction}
            submitLabel="Generate"
            fields={[
              {
                name: "year",
                label: "Year *",
                type: "number",
                required: true,
                defaultValue: String(new Date().getFullYear()),
              },
              {
                kind: "select",
                name: "month",
                label: "Month",
                required: true,
                options: Array.from({ length: 12 }, (_, index) => ({
                  value: String(index + 1),
                  label: new Date(2000, index, 1).toLocaleString("en", { month: "long" }),
                })),
              },
              { kind: "checkbox", name: "send_email", label: "Email the report to the owner" },
            ]}
          />
        </div>
      </header>

      {reports.length === 0 ? (
        <div className="p-xl flex flex-col items-center gap-sm text-center">
          <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
            assessment
          </span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">No reports yet</h2>
          <p className="font-body text-body-md text-light-on-surface-muted">
            The first monthly report is generated after the month-end cut-off, or on demand via the API.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-lg p-lg">
          {reports.map((report) => (
            <article
              key={report.id}
              className="border border-light-outline-variant rounded-md p-lg flex flex-col gap-sm"
            >
              <div className="flex items-center justify-between gap-sm">
                <h2 className="font-headline text-title-md text-light-on-surface">{report.period_label}</h2>
                <span
                  className={`px-sm py-xs rounded-full font-label text-label-sm capitalize ${
                    report.status === "ready" || report.status === "generated"
                      ? "bg-success-container text-on-success-container"
                      : report.status === "failed"
                        ? "bg-error-container text-on-error-container"
                        : "bg-neutral-container text-on-neutral-container"
                  }`}
                >
                  {report.status}
                </span>
              </div>
              <dl className="font-body text-body-sm text-light-on-surface-muted flex flex-col gap-xs">
                <div className="flex justify-between">
                  <dt>Generated</dt>
                  <dd>{formatDateTime(report.generated_at)}</dd>
                </div>
                <div className="flex justify-between">
                  <dt>Delivery</dt>
                  <dd className="capitalize">{report.delivery_status.replace(/_/g, " ")}</dd>
                </div>
              </dl>
              {report.last_error ?? report.last_delivery_error ? (
                <p className="font-body text-body-sm text-error">
                  {report.last_error ?? report.last_delivery_error}
                </p>
              ) : null}
              <div className="mt-auto flex items-center justify-end gap-md pt-sm">
                <a
                  href={`/api/reports/${report.id}/download`}
                  className="font-label text-label-md text-primary hover:underline"
                >
                  Download
                </a>
                <ActionDialog
                  title="Retry report"
                  triggerLabel="Retry"
                  triggerClass="font-label text-label-md text-light-on-surface hover:underline"
                  action={retryReportAction}
                  hidden={{ report_id: report.id }}
                  submitLabel="Retry"
                  fields={[]}
                />
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
