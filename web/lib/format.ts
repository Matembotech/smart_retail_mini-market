/** Display helpers for TZS money amounts, dates and avatar initials. */

const money = new Intl.NumberFormat("en-TZ", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

/** Formats a backend decimal string (e.g. "1500.00") as "TZS 1,500". */
export function formatMoney(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "TZS 0";
  const amount = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(amount)) return "TZS 0";
  return `TZS ${money.format(amount)}`;
}

/** Compact TZS label for chart axes and value chips, e.g. "TZS 1.2M". */
export function formatCompactMoney(
  value: string | number | null | undefined,
): string {
  if (value === null || value === undefined || value === "") return "TZS 0";
  const amount = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(amount)) return "TZS 0";
  const abs = Math.abs(amount);
  const sign = amount < 0 ? "-" : "";
  if (abs >= 1_000_000_000) {
    return `TZS ${sign}${trimZero(abs / 1_000_000_000)}B`;
  }
  if (abs >= 1_000_000) {
    return `TZS ${sign}${trimZero(abs / 1_000_000)}M`;
  }
  if (abs >= 1_000) {
    return `TZS ${sign}${trimZero(abs / 1_000)}K`;
  }
  return `TZS ${sign}${trimZero(abs)}`;
}

function trimZero(value: number): string {
  return value.toFixed(1).replace(/\.0$/, "");
}

/** Formats a backend quantity string without noisy trailing zeroes. */
export function formatQuantity(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "0";
  const amount = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(amount)) return "0";
  return new Intl.NumberFormat("en-TZ", {
    maximumFractionDigits: 4,
  }).format(amount);
}

/** "28 Dec" in East Africa Time, used for dense chart axes. */
export function formatShortDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    timeZone: "Africa/Dar_es_Salaam",
  }).format(date);
}

/** Two-letter initials for avatar chips, e.g. "Amina Juma" -> "AJ". */
export function initials(fullName: string): string {
  const words = fullName.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "?";
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[words.length - 1][0]).toUpperCase();
}

/** "22 Dec 2026, 14:22" in East Africa Time. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Africa/Dar_es_Salaam",
  }).format(date);
}

/** "22 Dec 2026" in East Africa Time. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "Africa/Dar_es_Salaam",
  }).format(date);
}
