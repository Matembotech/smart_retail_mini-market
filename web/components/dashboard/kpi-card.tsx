export type KpiTone = "sales" | "margin" | "low-stock" | "sync";

const toneClasses: Record<KpiTone, string> = {
  sales: "bg-kpi-sales",
  margin: "bg-kpi-margin",
  "low-stock": "bg-kpi-low-stock",
  sync: "bg-kpi-sync",
};

export function KpiCard({
  label,
  value,
  hint,
  icon,
  tone,
}: {
  label: string;
  value: string;
  hint: string;
  icon: string;
  tone: KpiTone;
}) {
  return (
    <article
      className={`flex min-h-[148px] min-w-0 flex-col gap-sm rounded-lg p-lg text-white shadow-md transition duration-200 motion-safe:hover:-translate-y-0.5 hover:shadow-lg sm:min-h-[168px] sm:gap-md xl:p-xl ${toneClasses[tone]}`}
    >
      <header className="flex min-w-0 items-start justify-between gap-md">
        <h2 className="min-w-0 flex-wrap pt-xs font-label text-label-lg font-semibold leading-snug text-white/85">
          {label}
        </h2>
        <span
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-white/15 ring-1 ring-white/20"
          aria-hidden="true"
        >
          <span className="material-symbols-outlined text-[22px] text-white">
            {icon}
          </span>
        </span>
      </header>
      <p className="min-w-0 break-words font-headline text-[clamp(1.3rem,1.1vw+0.85rem,1.75rem)] font-bold leading-tight text-white [overflow-wrap:anywhere]">
        {value}
      </p>
      <p className="mt-auto break-words font-body text-body-sm leading-snug text-white/80">
        {hint}
      </p>
    </article>
  );
}
