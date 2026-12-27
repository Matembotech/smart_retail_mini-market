"use client";

type CsvCell = string | number | boolean | null | undefined;
export type CsvRow = Record<string, CsvCell>;

function exportToCSV(data: CsvRow[], filename: string) {
  if (data.length === 0) return;
  const headers = Object.keys(data[0]);
  const csv = [
    headers.join(","),
    ...data.map((row) =>
      headers
        .map((h) => {
          const val = row[h];
          const str = String(val ?? "");
          return str.includes(",") || str.includes('"') || str.includes("\n")
            ? `"${str.replace(/"/g, '""')}"`
            : str;
        })
        .join(","),
    ),
  ].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.setAttribute("href", url);
  link.setAttribute("download", filename);
  link.style.visibility = "hidden";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

/** Client-side CSV download trigger for serializable tabular rows. */
export function ExportCsvButton({
  rows,
  filename,
  className,
}: {
  rows: CsvRow[];
  filename: string;
  className?: string;
}) {
  return (
    <button
      type="button"
      onClick={() => exportToCSV(rows, filename)}
      className={
        className ??
        "inline-flex items-center gap-xs rounded-sm border border-light-outline-variant bg-light-surface px-md py-sm font-label text-label-md text-light-on-surface hover:bg-light-surface-muted"
      }
    >
      <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
        download
      </span>
      Export CSV
    </button>
  );
}
