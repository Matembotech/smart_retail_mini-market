export default function DashboardLoading() {
  return (
    <div
      className="flex w-full min-w-0 animate-pulse flex-col gap-lg sm:gap-xl"
      aria-busy="true"
      aria-label="Loading page"
    >
      <section className="grid grid-cols-1 gap-md sm:grid-cols-2 sm:gap-lg lg:grid-cols-4">
        <div className="h-[148px] rounded-lg bg-light-surface-muted sm:h-[168px]" />
        <div className="h-[148px] rounded-lg bg-light-surface-muted sm:h-[168px]" />
        <div className="h-[148px] rounded-lg bg-light-surface-muted sm:h-[168px]" />
        <div className="h-[148px] rounded-lg bg-light-surface-muted sm:h-[168px]" />
      </section>

      <section className="flex w-full min-w-0 flex-col gap-md rounded-lg border border-light-outline-variant bg-light-surface-card p-lg shadow-sm sm:gap-lg sm:p-xl">
        <div className="h-6 w-48 max-w-full rounded-sm bg-light-surface-muted" />
        <div className="h-4 w-72 max-w-full rounded-sm bg-light-surface-muted" />
        <div className="h-[260px] w-full rounded-lg bg-light-surface-muted sm:h-[320px]" />
      </section>

      <section className="grid gap-lg [grid-template-columns:repeat(auto-fit,minmax(min(100%,22rem),1fr))]">
        <div className="flex min-w-0 flex-col gap-md rounded-lg border border-light-outline-variant bg-light-surface-card p-lg shadow-sm sm:p-xl">
          <div className="h-5 w-40 max-w-full rounded-sm bg-light-surface-muted" />
          <div className="h-4 w-56 max-w-full rounded-sm bg-light-surface-muted" />
          <div className="h-56 w-full rounded-lg bg-light-surface-muted" />
        </div>
        <div className="flex min-w-0 flex-col gap-md rounded-lg border border-light-outline-variant bg-light-surface-card p-lg shadow-sm sm:p-xl">
          <div className="h-5 w-40 max-w-full rounded-sm bg-light-surface-muted" />
          <div className="h-4 w-56 max-w-full rounded-sm bg-light-surface-muted" />
          <div className="h-56 w-full rounded-lg bg-light-surface-muted" />
        </div>
      </section>
    </div>
  );
}
