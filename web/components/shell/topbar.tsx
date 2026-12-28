"use client";

import { usePathname } from "next/navigation";
import { useState, type RefObject } from "react";

import { logoutAction } from "@/lib/actions/auth";
import type { UserSummary } from "@/lib/api-types";
import { initials } from "@/lib/format";
import { pageTitles } from "@/lib/navigation";

function SearchField({ className = "" }: { className?: string }) {
  return (
    <div className={`relative min-w-0 ${className}`}>
      <span
        className="material-symbols-outlined pointer-events-none absolute left-md top-1/2 -translate-y-1/2 text-[18px] text-light-on-surface-muted"
        aria-hidden="true"
      >
        search
      </span>
      <input
        type="search"
        aria-label="Global search"
        placeholder="Search products, sales, staff..."
        className="h-10 w-full min-w-0 rounded-sm border border-light-outline-variant bg-light-surface py-xs pl-2xl pr-md text-body-sm text-light-on-surface placeholder:text-light-on-surface-muted focus:border-primary focus:ring-1 focus:ring-primary"
      />
    </div>
  );
}

function DateRangeButton({ className = "" }: { className?: string }) {
  return (
    <button
      type="button"
      title="Filter date range · 23 Nov – 22 Dec 2026"
      className={`h-10 min-w-0 items-center gap-xs rounded-sm border border-light-outline-variant bg-light-surface-card px-md py-xs text-body-sm text-light-on-surface hover:bg-light-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${className}`}
    >
      <span
        className="material-symbols-outlined shrink-0 text-[16px] text-light-on-surface-muted"
        aria-hidden="true"
      >
        calendar_today
      </span>
      <span className="truncate text-label-md">23 Nov – 22 Dec 2026</span>
    </button>
  );
}

function LanguageToggle({
  locale,
  onChange,
}: {
  locale: "en" | "sw";
  onChange: (locale: "en" | "sw") => void;
}) {
  return (
    <div
      className="inline-flex shrink-0 items-center rounded-full border border-light-outline-variant bg-light-surface p-xs"
      role="group"
      aria-label="Language toggle"
    >
      <button
        type="button"
        aria-pressed={locale === "en"}
        onClick={() => onChange("en")}
        className={`min-h-8 rounded-full px-sm py-xs font-body text-label-sm ${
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
        onClick={() => onChange("sw")}
        className={`min-h-8 rounded-full px-sm py-xs font-body text-label-sm ${
          locale === "sw"
            ? "bg-primary text-on-primary"
            : "text-light-on-surface-muted hover:text-light-on-surface"
        }`}
      >
        SW
      </button>
    </div>
  );
}

/**
 * Responsive sticky top bar.
 * - Desktop (>=1024px): breadcrumb, search, date range, language, notifications
 *   and profile in a single row.
 * - Tablet & mobile (<1024px): compact primary row (hamburger on mobile, page
 *   title, notifications, profile) plus a wrapping secondary controls row with
 *   search, date range and language so nothing essential is hidden.
 */
export function TopBar({
  user,
  unreadNotifications = 0,
  onOpenMenu,
  menuOpen = false,
  menuButtonRef,
}: {
  user: UserSummary;
  unreadNotifications?: number;
  onOpenMenu?: () => void;
  menuOpen?: boolean;
  menuButtonRef?: RefObject<HTMLButtonElement | null>;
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
    <header className="sticky top-0 z-30 border-b border-light-outline-variant bg-light-surface-card">
      <div className="flex min-h-16 min-w-0 items-center gap-sm px-4 sm:px-6 lg:gap-md lg:px-6 xl:px-8">
        <div className="flex min-w-0 flex-1 items-center gap-sm">
          <button
            ref={menuButtonRef}
            type="button"
            onClick={onOpenMenu}
            aria-label="Open navigation menu"
            aria-expanded={menuOpen}
            aria-controls="mobile-navigation-drawer"
            title="Open navigation menu"
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-sm text-light-on-surface-muted hover:bg-light-surface-muted hover:text-light-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary md:hidden"
          >
            <span
              className="material-symbols-outlined text-[24px]"
              aria-hidden="true"
            >
              menu
            </span>
          </button>

          <nav
            aria-label="Breadcrumb"
            className="flex min-w-0 flex-1 items-center gap-xs text-body-sm text-light-on-surface-muted"
          >
            <span className="hidden lg:inline">Smart Retail</span>
            <span aria-hidden="true" className="hidden lg:inline">
              /
            </span>
            <h1 className="min-w-0 truncate font-headline text-title-md text-light-on-surface">
              {title}
            </h1>
          </nav>
        </div>

        <div className="flex shrink-0 items-center gap-xs sm:gap-sm lg:gap-md">
          <SearchField className="hidden w-36 lg:block xl:w-56 2xl:w-64" />
          <div className="hidden lg:block">
            <DateRangeButton className="inline-flex max-w-[168px] xl:max-w-none" />
          </div>
          <div className="hidden lg:block">
            <LanguageToggle locale={locale} onChange={setLocale} />
          </div>

          <button
            type="button"
            aria-label={`Notifications (${unreadNotifications} unread)`}
            title="Notifications"
            className="relative inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-sm text-light-on-surface-muted hover:bg-light-surface-muted hover:text-light-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span
              className="material-symbols-outlined text-[20px]"
              aria-hidden="true"
            >
              notifications
            </span>
            {unreadNotifications > 0 ? (
              <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-0.5 font-mono text-mono-sm text-on-accent">
                {unreadNotifications > 99 ? "99+" : unreadNotifications}
              </span>
            ) : null}
          </button>

          <details className="relative shrink-0">
            <summary
              aria-label="Owner profile menu"
              className="inline-flex min-h-10 cursor-pointer list-none items-center gap-xs rounded-sm py-xs pl-xs pr-xs hover:bg-light-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:pr-sm [&::-webkit-details-marker]:hidden"
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary font-headline text-label-md text-on-primary">
                {initials(user.full_name)}
              </span>
              <span
                className="material-symbols-outlined hidden text-[18px] text-light-on-surface-muted sm:inline"
                aria-hidden="true"
              >
                expand_more
              </span>
            </summary>
            <div className="absolute right-0 top-full z-50 mt-sm flex w-56 max-w-[calc(100vw-2rem)] flex-col rounded-md border border-light-outline-variant bg-light-surface-card p-sm shadow-lg">
              <div className="mb-xs min-w-0 border-b border-light-outline-variant px-sm py-xs">
                <p className="truncate font-body text-title-sm text-light-on-surface">
                  {user.full_name}
                </p>
                <p className="truncate font-body text-body-sm text-light-on-surface-muted">
                  {user.username ? `@${user.username}` : user.role}
                </p>
              </div>
              <form action={logoutAction}>
                <button
                  type="submit"
                  className="min-h-10 w-full rounded-sm px-sm py-xs text-left font-body text-body-md text-light-on-surface hover:bg-light-surface-muted"
                >
                  Sign out
                </button>
              </form>
            </div>
          </details>
        </div>
      </div>

      {/* Secondary row for tablet & mobile: search, date range and language. */}
      <div className="flex min-w-0 flex-wrap items-center gap-sm border-t border-light-outline-variant px-4 py-2 sm:px-6 lg:hidden">
        <SearchField className="min-w-0 flex-1 basis-full sm:basis-0" />
        <DateRangeButton className="inline-flex flex-1 justify-start sm:flex-none" />
        <LanguageToggle locale={locale} onChange={setLocale} />
      </div>
    </header>
  );
}
