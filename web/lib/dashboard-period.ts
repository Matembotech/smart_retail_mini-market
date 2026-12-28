import type { DashboardRange } from "@/lib/dashboard-types";
import { formatDate } from "@/lib/format";

/** Business timezone used by the backend for period boundaries. */
export const DASHBOARD_TIMEZONE = "Africa/Dar_es_Salaam";

export const DASHBOARD_RANGE_OPTIONS: { value: DashboardRange; label: string }[] = [
  { value: "today", label: "Today" },
  { value: "week", label: "This Week" },
  { value: "month", label: "This Month" },
  { value: "year", label: "This Year" },
  { value: "custom", label: "Custom Date Range" },
];

export type SearchParamsRecord = Record<string, string | string[] | undefined>;

export type ResolvedDashboardPeriod = {
  range: DashboardRange;
  startDate: string;
  endDate: string;
  label: string;
  customFrom: string;
  customTo: string;
  error?: string;
};

function first(value: string | string[] | undefined): string {
  return Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
}

function isDashboardRange(value: string): value is DashboardRange {
  return (
    value === "today" ||
    value === "week" ||
    value === "month" ||
    value === "year" ||
    value === "custom"
  );
}

/** Current local business date as YYYY-MM-DD in East Africa Time. */
export function localBusinessDate(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: DASHBOARD_TIMEZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const year = parts.find((part) => part.type === "year")?.value ?? "1970";
  const month = parts.find((part) => part.type === "month")?.value ?? "01";
  const day = parts.find((part) => part.type === "day")?.value ?? "01";
  return `${year}-${month}-${day}`;
}

function parseDateOnly(value: string): Date | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const [year, month, day] = value.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (
    date.getUTCFullYear() !== year ||
    date.getUTCMonth() !== month - 1 ||
    date.getUTCDate() !== day
  ) {
    return null;
  }
  return date;
}

function isoDate(date: Date): string {
  return date.toISOString().slice(0, 10);
}

function shiftDays(value: string, days: number): string {
  const date = parseDateOnly(value);
  if (!date) return value;
  date.setUTCDate(date.getUTCDate() + days);
  return isoDate(date);
}

export function resolveDashboardPeriod(
  params: SearchParamsRecord,
  now: Date = new Date(),
): ResolvedDashboardPeriod {
  const rawRange = first(params.range);
  const range: DashboardRange = isDashboardRange(rawRange) ? rawRange : "today";
  const today = localBusinessDate(now);
  const defaultFrom = `${today.slice(0, 7)}-01`;
  const defaultTo = today;

  let startDate = today;
  let endDate = today;
  let customFrom = defaultFrom;
  let customTo = defaultTo;
  let error: string | undefined;

  if (range === "week") {
    const todayDate = parseDateOnly(today);
    const weekday = todayDate ? todayDate.getUTCDay() : 1; // 0 = Sunday
    startDate = shiftDays(today, -((weekday + 6) % 7)); // Monday
  } else if (range === "month") {
    startDate = defaultFrom;
  } else if (range === "year") {
    startDate = `${today.slice(0, 4)}-01-01`;
  } else if (range === "custom") {
    const fromRaw = first(params.from);
    const toRaw = first(params.to);
    const fromDate = parseDateOnly(fromRaw);
    const toDate = parseDateOnly(toRaw);

    if (!fromDate || !toDate) {
      error = "Choose a valid start date and end date.";
      customFrom = fromDate ? isoDate(fromDate) : defaultFrom;
      customTo = toDate ? isoDate(toDate) : defaultTo;
      startDate = defaultFrom;
      endDate = defaultTo;
    } else if (toDate.getTime() < fromDate.getTime()) {
      error = "The end date must be on or after the start date.";
      customFrom = isoDate(fromDate);
      customTo = isoDate(toDate);
      startDate = defaultFrom;
      endDate = defaultTo;
    } else {
      customFrom = isoDate(fromDate);
      customTo = isoDate(toDate);
      startDate = customFrom;
      endDate = customTo;
    }
  }

  const prefix: Record<DashboardRange, string> = {
    today: "Today",
    week: "This week",
    month: "This month",
    year: "This year",
    custom: "Custom range",
  };
  const dates =
    startDate === endDate
      ? formatDate(startDate)
      : `${formatDate(startDate)} – ${formatDate(endDate)}`;

  return {
    range,
    startDate,
    endDate,
    label: `${prefix[range]} · ${dates}`,
    customFrom,
    customTo,
    error,
  };
}

export function dashboardPeriodHref(
  range: DashboardRange,
  from?: string,
  to?: string,
): string {
  const params = new URLSearchParams({ range });
  if (range === "custom" && from && to) {
    params.set("from", from);
    params.set("to", to);
  }
  return `/dashboard?${params.toString()}`;
}
