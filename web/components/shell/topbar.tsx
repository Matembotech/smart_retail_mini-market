"use client";

import { usePathname } from "next/navigation";
import { useState } from "react";

import { logoutAction } from "@/lib/actions/auth";
import type { UserSummary } from "@/lib/api-types";
import { initials } from "@/lib/format";
import { pageTitles } from "@/lib/navigation";

/**
 * Sticky top bar: breadcrumb, global search, date-range filter, EN/SW toggle,
 * notifications and the owner profile menu (Stitch reference top bar).
 */
export function TopBar({
  user,
  unreadNotifications = 0,
}: {
  user: UserSummary;
  unreadNotifications?: number;
}) {
  const pathname = usePathname();
  const [locale, setLocale] = useState<"en" | "sw">("en");

  const title =
    pageTitles[pathname] ??
    pageTitles[
      Object.keys(pageTitles).find(
        (href) => href !== "/dashboard" && pathname.startsWith(`${href}/`),
      ) ?? ""
    ] ??
    "Dashboard overview";

  return (
    <header className="sticky top-0 z-20 h-16 bg-light-surface-card border-b border-light-outline-variant px-lg flex items-center justify-between gap-lg">
      <div className="flex items-center gap-sm min-w-0">
        <nav
          aria-label="Breadcrumb"
          className="flex items-center gap-xs text-body-sm text-light-on-surface-muted"
        >
          <span>Smart Retail</span>
          <span aria-hidden="true">/</span>
          <h1 className="font-headline text-title-md text-light-on-surface truncate">
            {title}
          </h1>
        </nav>
      </div>

      <div className="flex items-center gap-md">
        <div className="relative hidden md:block w-64">
          <span
            className="material-symbols-outlined text-[18px] text-light-on-surface-muted absolute left-md top-1/2 -translate-y-1/2 pointer-events-none"
            aria-hidden="true"
          >
            search
          </span>
          <input
            type="search"
            aria-label="Global search"
            placeholder="Search products, sales, staff..."
            className="w-full pl-2xl pr-md py-xs rounded-sm border border-light-outline-variant bg-light-surface text-body-sm text-light-on-surface placeholder:text-light-on-surface-muted focus:border-primary focus:ring-1 focus:ring-primary"
          />
        </div>

        <button
          type="button"
          title="Filter date range"
          className="hidden sm:inline-flex items-center gap-xs px-md py-xs rounded-sm border border-light-outline-variant bg-light-surface-card text-body-sm text-light-on-surface hover:bg-light-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <span
            className="material-symbols-outlined text-[16px] text-light-on-surface-muted"
            aria-hidden="true"
          >
            calendar_today
          </span>
          <span className="text-label-md">23 Nov – 22 Dec 2026</span>
        </button>

        <div
          className="inline-flex items-center rounded-full border border-light-outline-variant bg-light-surface p-xs"
          role="group"
          aria-label="Language toggle"
        >
          <button
            type="button"
            aria-pressed={locale === "en"}
            onClick={() => setLocale("en")}
            className={`px-sm py-xs rounded-full font-body text-label-sm ${
              locale === "en"
                ? "bg-primary text-on-primary"
                : "text-light-on-surface-muted hover:text-light-on-surface"
            }`}
          >
            EN
          </button>
          <button
            type="button"
            aria-pressed={locale === "sw"}
            onClick={() => setLocale("sw")}
            className={`px-sm py-xs rounded-full font-body text-label-sm ${
              locale === "sw"
                ? "bg-primary text-on-primary"
                : "text-light-on-surface-muted hover:text-light-on-surface"
            }`}
          >
            SW
          </button>
        </div>

        <button
          type="button"
          aria-label={`Notifications (${unreadNotifications} unread)`}
          title="Notifications"
          className="relative inline-flex items-center justify-center w-9 h-9 rounded-sm text-light-on-surface-muted hover:bg-light-surface-muted hover:text-light-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <span
            className="material-symbols-outlined text-[20px]"
            aria-hidden="true"
          >
            notifications
          </span>
          {unreadNotifications > 0 ? (
            <span className="absolute top-1 right-1 w-4 h-4 rounded-full bg-accent text-on-accent font-mono text-mono-sm flex items-center justify-center">
              {unreadNotifications > 99 ? "99+" : unreadNotifications}
            </span>
          ) : null}
        </button>

        <details className="relative">
          <summary
            aria-label="Owner profile menu"
            className="list-none inline-flex items-center gap-sm pl-xs pr-sm py-xs rounded-sm hover:bg-light-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary cursor-pointer [&::-webkit-details-marker]:hidden"
          >
            <span className="w-8 h-8 rounded-full bg-primary text-on-primary font-headline text-label-md flex items-center justify-center">
              {initials(user.full_name)}
            </span>
            <span
              className="material-symbols-outlined text-[18px] text-light-on-surface-muted"
              aria-hidden="true"
            >
              expand_more
            </span>
          </summary>
          <div className="absolute right-0 top-full mt-sm w-56 rounded-md border border-light-outline-variant bg-light-surface-card shadow-lg p-sm flex flex-col">
            <div className="px-sm py-xs border-b border-light-outline-variant mb-xs">
              <p className="font-body text-title-sm text-light-on-surface truncate">
                {user.full_name}
              </p>
              <p className="font-body text-body-sm text-light-on-surface-muted truncate">
                {user.username ? `@${user.username}` : user.role}
              </p>
            </div>
            <form action={logoutAction}>
              <button
                type="submit"
                className="w-full text-left rounded-sm px-sm py-xs font-body text-body-md text-light-on-surface hover:bg-light-surface-muted"
              >
                Sign out
              </button>
            </form>
          </div>
        </details>
      </div>
    </header>
  );
}
