"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import {
  DASHBOARD_RANGE_OPTIONS,
  dashboardPeriodHref,
  type ResolvedDashboardPeriod,
} from "@/lib/dashboard-period";

/**
 * Period selector for the dashboard. Range buttons are real links (shareable,
 * open-in-new-tab friendly); the custom range form pushes client-side so the
 * server component re-fetches `/dashboard/summary` with the chosen dates.
 *
 * On narrow screens the range row scrolls horizontally inside its own card
 * instead of forcing the page to overflow; the custom form stacks vertically.
 */
export function SalesRangeFilters({
  period,
}: {
  period: ResolvedDashboardPeriod;
}) {
  return (
    <div className="flex w-full min-w-0 flex-col items-stretch gap-md sm:w-auto sm:items-end">
      <div
        role="group"
        aria-label="Sales performance date range"
        className="-mx-1 flex w-full min-w-0 items-center gap-xs overflow-x-auto px-1 pb-1 scrollbar-thin sm:w-auto sm:flex-wrap sm:overflow-visible"
      >
        {DASHBOARD_RANGE_OPTIONS.map((option) => {
          const active = period.range === option.value;
          const href =
            option.value === "custom"
              ? dashboardPeriodHref("custom", period.customFrom, period.customTo)
              : dashboardPeriodHref(option.value);
          return (
            <Link
              key={option.value}
              href={href}
              scroll={false}
              aria-current={active ? "page" : undefined}
              className={`inline-flex min-h-9 shrink-0 items-center whitespace-nowrap rounded-full border px-md py-xs font-label text-label-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                active
                  ? "border-kpi-sales bg-kpi-sales text-white"
                  : "border-light-outline-variant bg-light-surface-card text-light-on-surface-muted hover:bg-light-surface-muted hover:text-light-on-surface"
              }`}
            >
              {option.label}
            </Link>
          );
        })}
      </div>

      {period.range === "custom" ? (
        <CustomRangeForm
          key={`${period.customFrom}:${period.customTo}`}
          defaultFrom={period.customFrom}
          defaultTo={period.customTo}
        />
      ) : null}

      {period.error ? (
        <p role="alert" className="break-words font-body text-body-sm text-error">
          {period.error}
        </p>
      ) : null}
    </div>
  );
}

function CustomRangeForm({
  defaultFrom,
  defaultTo,
}: {
  defaultFrom: string;
  defaultTo: string;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [from, setFrom] = useState(defaultFrom);
  const [to, setTo] = useState(defaultTo);

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!from || !to) return;
    startTransition(() => {
      router.push(dashboardPeriodHref("custom", from, to), { scroll: false });
    });
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex w-full min-w-0 flex-col gap-md rounded-md border border-light-outline-variant bg-light-surface p-md sm:w-auto sm:flex-row sm:flex-wrap sm:items-end"
    >
      <input type="hidden" name="range" value="custom" />
      <label className="flex w-full min-w-0 flex-col gap-xs font-label text-label-md text-light-on-surface-muted sm:w-auto">
        From
        <input
          type="date"
          name="from"
          required
          value={from}
          max={to || undefined}
          onChange={(event) => setFrom(event.target.value)}
          className="min-h-10 w-full min-w-0 rounded-sm border border-light-outline-variant bg-light-surface-card px-sm py-xs font-body text-body-sm text-light-on-surface focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary sm:w-auto"
        />
      </label>
      <label className="flex w-full min-w-0 flex-col gap-xs font-label text-label-md text-light-on-surface-muted sm:w-auto">
        To
        <input
          type="date"
          name="to"
          required
          value={to}
          min={from || undefined}
          onChange={(event) => setTo(event.target.value)}
          className="min-h-10 w-full min-w-0 rounded-sm border border-light-outline-variant bg-light-surface-card px-sm py-xs font-body text-body-sm text-light-on-surface focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary sm:w-auto"
        />
      </label>
      <button
        type="submit"
        disabled={pending}
        className="inline-flex min-h-10 w-full items-center justify-center gap-xs rounded-sm bg-primary px-lg py-sm font-label text-label-md text-on-primary transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 disabled:cursor-wait disabled:opacity-70 sm:w-auto"
      >
        {pending ? "Applying…" : "Apply range"}
      </button>
    </form>
  );
}
