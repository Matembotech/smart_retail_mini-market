import { redirect } from "next/navigation";

import { Sidebar } from "@/components/shell/sidebar";
import { TopBar } from "@/components/shell/topbar";
import { ToastProvider } from "@/components/toast";
import { ApiError, apiFetch, getAccessToken } from "@/lib/api";
import { cachedApiFetch } from "@/lib/cached-api";
import type { UserSummary } from "@/lib/api-types";
import { logoutAction } from "@/lib/actions/auth";

type Monitoring = {
  sync_conflicts?: number;
  pending_notifications?: number;
};

/**
 * Shared shell for every owner-dashboard page: session guard, fixed sidebar,
 * sticky top bar and the centered 1200px content column.
 *
 * Every route below this layout is authenticated and reads the session
 * cookie, so the segment opts out of instant-navigation validation.
 */
export const instant = false;

export default async function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  if (!(await getAccessToken())) redirect("/login");

  let user: UserSummary;
  let syncConflicts = 0;
  let unreadNotifications = 0;
  try {
    [user, syncConflicts, unreadNotifications] = await Promise.all([
      cachedApiFetch<UserSummary>("/me"),
      apiFetch<{ sync_conflicts?: number }>("/monitoring/operations").then(
        (m) => m.sync_conflicts ?? 0,
      ),
      apiFetch<{ unread_count?: number }>("/notifications?limit=1").then(
        (n) => n.unread_count ?? 0,
      ),
    ]);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) redirect("/login");
    if (error instanceof ApiError && error.code === "PASSWORD_CHANGE_REQUIRED") {
      redirect("/change-password");
    }
    return (
      <div className="min-h-screen flex items-center justify-center bg-light-surface p-page-margin">
        <div className="max-w-[448px] w-full bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-md">
          <h1 className="font-headline text-headline-sm text-light-on-surface">
            Can&apos;t reach the backend
          </h1>
          <p className="font-body text-body-md text-light-on-surface-muted">
            {error instanceof ApiError
              ? error.message
              : "Unexpected error while loading your session."}
          </p>
          <div className="flex items-center gap-md">
            <a
              href="/dashboard"
              className="inline-flex items-center justify-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90"
            >
              Try again
            </a>
            <form action={logoutAction}>
              <button
                type="submit"
                className="inline-flex items-center justify-center rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
              >
                Sign out
              </button>
            </form>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex bg-light-surface">
      <Sidebar user={user} syncConflicts={syncConflicts} unreadNotifications={unreadNotifications} />
      <div className="flex-1 min-w-0 flex flex-col">
        <TopBar user={user} unreadNotifications={unreadNotifications} />
        <main className="flex-1 w-full max-w-[1200px] mx-auto p-page-margin flex flex-col gap-xl">
          <ToastProvider>{children}</ToastProvider>
        </main>
      </div>
    </div>
  );
}
