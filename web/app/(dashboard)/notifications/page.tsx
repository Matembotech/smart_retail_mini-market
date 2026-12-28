import { ActionDialog } from "@/components/action-dialog";
import { apiFetch } from "@/lib/api";
import {
  processDueNotificationsAction,
  retryNotificationAction,
  runSchedulerAction,
} from "@/lib/actions/forms";
import { formatDateTime } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Notifications · Smart Retail Management" };

type Notification = {
  id: string;
  status?: string;
  channel?: string;
  kind?: string;
  recipient_user_id?: string | null;
  recipient_email?: string | null;
  subject?: string | null;
  body?: string | null;
  message?: string | null;
  attempts?: number;
  last_error?: string | null;
  read_at?: string | null;
  created_at?: string;
};

type NotificationList = { items: Notification[]; total: number; unread_count?: number };

type SchedulerStatus = {
  enabled: boolean;
  loop_running: boolean;
  cycle_in_progress: boolean;
  environment: string;
  poll_interval_seconds: number;
  monthly_report_enabled: boolean;
  monthly_report_day: number;
  timezone: string;
  cycles_executed: number;
  cycles_skipped: number;
  cycles_failed: number;
};

type Monitoring = {
  database: string;
  pending_payments: number;
  failed_payments: number;
  pending_notifications: number;
  failed_notifications: number;
  pending_reports: number;
  failed_reports: number;
  sync_conflicts: number;
  failed_sync_operations: number;
  unresolved_stock_conflicts: number;
  generated_at: string;
};

function Stat({ label, value, tone = "" }: { label: string; value: string | number; tone?: string }) {
  return (
    <div className="rounded-sm bg-light-surface px-md py-sm flex flex-col gap-xs">
      <p className="font-label text-label-md text-light-on-surface-muted">{label}</p>
      <p className={`font-mono text-mono-md ${tone || "text-light-on-surface"}`}>{value}</p>
    </div>
  );
}

export default async function NotificationsPage() {
  const [notifications, scheduler, monitoring] = await Promise.all([
    apiFetch<NotificationList>("/notifications?limit=50"),
    apiFetch<SchedulerStatus>("/scheduler/status"),
    apiFetch<Monitoring>("/monitoring/operations"),
  ]);

  return (
    <>
      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
        <header className="flex flex-wrap items-center justify-between gap-md">
          <div>
            <h1 className="font-headline text-headline-sm text-light-on-surface">Operational health</h1>
            <p className="font-body text-body-sm text-light-on-surface-muted">
              Database: {monitoring.database} · generated {formatDateTime(monitoring.generated_at)}
            </p>
          </div>
        </header>
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-md">
          <Stat label="Pending payments" value={monitoring.pending_payments} />
          <Stat label="Failed payments" value={monitoring.failed_payments} tone={monitoring.failed_payments ? "text-error" : ""} />
          <Stat label="Pending notifications" value={monitoring.pending_notifications} />
          <Stat label="Failed notifications" value={monitoring.failed_notifications} tone={monitoring.failed_notifications ? "text-error" : ""} />
          <Stat label="Pending reports" value={monitoring.pending_reports} />
          <Stat label="Failed reports" value={monitoring.failed_reports} tone={monitoring.failed_reports ? "text-error" : ""} />
          <Stat label="Sync conflicts" value={monitoring.sync_conflicts} tone={monitoring.sync_conflicts ? "text-warning" : ""} />
          <Stat label="Failed sync ops" value={monitoring.failed_sync_operations} tone={monitoring.failed_sync_operations ? "text-error" : ""} />
          <Stat label="Stock conflicts" value={monitoring.unresolved_stock_conflicts} tone={monitoring.unresolved_stock_conflicts ? "text-warning" : ""} />
        </div>
      </section>

      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
        <header className="flex flex-wrap items-center justify-between gap-md">
          <div>
            <h2 className="font-headline text-headline-sm text-light-on-surface">Scheduler</h2>
            <p className="font-body text-body-sm text-light-on-surface-muted">
              Monthly reports run on day {scheduler.monthly_report_day} at{" "}
              {scheduler.timezone} · poll every {scheduler.poll_interval_seconds}s
            </p>
          </div>
          <div className="flex items-center gap-sm">
            <ActionDialog
              title="Run scheduler now"
              triggerLabel="Run scheduler"
              action={runSchedulerAction}
              submitLabel="Run now"
              fields={[]}
            />
            <ActionDialog
              title="Process due notifications"
              triggerLabel="Process notifications"
              triggerClass="inline-flex items-center gap-xs rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
              action={processDueNotificationsAction}
              submitLabel="Process now"
              fields={[]}
            />
          </div>
        </header>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-md">
          <Stat label="Enabled" value={scheduler.enabled ? "yes" : "no"} />
          <Stat label="Loop running" value={scheduler.loop_running ? "yes" : "no"} />
          <Stat label="Cycles executed" value={scheduler.cycles_executed} />
          <Stat label="Cycles failed" value={scheduler.cycles_failed} tone={scheduler.cycles_failed ? "text-error" : ""} />
        </div>
      </section>

      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
        <header className="flex items-center justify-between px-lg py-md border-b border-light-outline-variant">
          <h2 className="font-headline text-headline-sm text-light-on-surface">Notifications</h2>
          <p className="font-body text-body-sm text-light-on-surface-muted">
            {notifications.total} total · {notifications.unread_count ?? 0} unread
          </p>
        </header>
        {notifications.items.length === 0 ? (
          <p className="p-xl font-body text-body-md text-light-on-surface-muted">
            No notifications yet. Report deliveries and system alerts show up here.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left font-body text-body-md">
              <thead>
                <tr className="bg-light-surface text-light-on-surface-muted font-label text-label-md">
                  <th className="px-lg py-sm">Notification</th>
                  <th className="px-lg py-sm">Channel</th>
                  <th className="px-lg py-sm">Recipient</th>
                  <th className="px-lg py-sm">Created</th>
                  <th className="px-lg py-sm">Read</th>
                  <th className="px-lg py-sm">Status</th>
                  <th className="px-lg py-sm text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {notifications.items.map((notification) => (
                  <tr key={notification.id} className="border-t border-light-outline-variant align-top">
                    <td className="px-lg py-sm">
                      <p className="font-medium text-light-on-surface">
                        {notification.subject ?? notification.message ?? "Notification"}
                      </p>
                      {notification.body ? (
                        <p className="font-body text-body-sm text-light-on-surface-muted line-clamp-2 max-w-[28rem]">
                          {notification.body}
                        </p>
                      ) : null}
                      {notification.last_error ? (
                        <p className="font-body text-body-sm text-error">{notification.last_error}</p>
                      ) : null}
                    </td>
                    <td className="px-lg py-sm capitalize">
                      {(notification.channel ?? "in_app").replace(/_/g, "-")}
                    </td>
                    <td className="px-lg py-sm">
                      {notification.recipient_email ?? (notification.channel === "in_app" ? "Employee in-app" : "—")}
                    </td>
                    <td className="px-lg py-sm">{formatDateTime(notification.created_at)}</td>
                    <td className="px-lg py-sm">
                      {notification.read_at ? (
                        <span className="text-success font-label text-label-sm">Read</span>
                      ) : (
                        <span className="text-warning font-label text-label-sm">Unread</span>
                      )}
                    </td>
                    <td className="px-lg py-sm">
                      <span
                        className={`px-sm py-xs rounded-full font-label text-label-sm capitalize ${
                          notification.status === "sent"
                            ? "bg-success-container text-on-success-container"
                            : notification.status === "failed"
                              ? "bg-error-container text-on-error-container"
                              : "bg-neutral-container text-on-neutral-container"
                        }`}
                      >
                        {notification.status ?? "unknown"}
                      </span>
                    </td>
                    <td className="px-lg py-sm text-right">
                      {notification.status !== "sent" ? (
                        <ActionDialog
                          title="Retry notification"
                          triggerLabel="Retry"
                          triggerClass="font-label text-label-md text-primary hover:underline"
                          action={retryNotificationAction}
                          hidden={{ notification_id: notification.id }}
                          submitLabel="Retry"
                          fields={[]}
                        />
                      ) : (
                        <span className="text-light-on-surface-muted font-label text-label-sm">—</span>
                      )}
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
