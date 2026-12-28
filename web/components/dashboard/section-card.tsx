export function SectionCard({
  title,
  subtitle,
  children,
  action,
  className = "",
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`flex w-full min-w-0 flex-col gap-md rounded-lg border border-light-outline-variant bg-light-surface-card p-lg shadow-sm sm:gap-lg sm:p-xl ${className}`}
    >
      <header className="flex min-w-0 flex-wrap items-start justify-between gap-x-lg gap-y-md">
        <div className="min-w-0 max-w-full flex-1 basis-full sm:basis-auto">
          <h2 className="break-words font-headline text-headline-sm text-light-on-surface">
            {title}
          </h2>
          {subtitle ? (
            <p className="mt-xs break-words font-body text-body-sm text-light-on-surface-muted">
              {subtitle}
            </p>
          ) : null}
        </div>
        {action ? (
          <div className="min-w-0 max-w-full sm:shrink-0">{action}</div>
        ) : null}
      </header>
      <div className="flex w-full min-w-0 flex-1 flex-col">{children}</div>
    </section>
  );
}
