import { redirect } from "next/navigation";

import { DashboardShell } from "@/components/shell/dashboard-shell";
import { ApiError, apiFetch, getAccessToken } from "@/lib/api";
import { cachedApiFetch } from "@/lib/cached-api";
import type { UserSummary } from "@/lib/api-types";
import { logoutAction } from "@/lib/actions/auth";

/**
 * Shared shell for every owner-dashboard page: session guard, responsive
 * sidebar/drawer navigation, sticky top bar and the fluid content column.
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
      <div className="flex min-h-screen items-center justify-center bg-light-surface p-4 sm:p-6">
        <div className="flex w-full max-w-[448px] flex-col gap-md rounded-lg border border-light-outline-variant bg-light-surface-card p-lg shadow-sm sm:p-xl">
          <h1 className="font-headline text-headline-sm text-light-on-surface">
            Can&apos;t reach the backend
          </h1>
          <p className="break-words font-body text-body-md text-light-on-surface-muted">
            {error instanceof ApiError
              ? error.message
              : "Unexpected error while loading your session."}
          </p>
          <div className="flex flex-wrap items-center gap-md">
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
    <DashboardShell
      user={user}
      syncConflicts={syncConflicts}
      unreadNotifications={unreadNotifications}
    >
      {children}
    </DashboardShell>
  );
}
