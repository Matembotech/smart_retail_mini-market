export default function DashboardLoading() {
  return (
    <div className="flex flex-col gap-xl animate-pulse" aria-busy="true" aria-label="Loading page">
      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-md">
        <div className="h-6 w-48 rounded-sm bg-light-surface-muted" />
        <div className="h-4 w-72 rounded-sm bg-light-surface-muted" />
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-md pt-sm">
          <div className="h-20 rounded-md bg-light-surface-muted" />
          <div className="h-20 rounded-md bg-light-surface-muted" />
          <div className="h-20 rounded-md bg-light-surface-muted" />
          <div className="h-20 rounded-md bg-light-surface-muted" />
        </div>
      </section>

      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-md">
        <div className="h-5 w-40 rounded-sm bg-light-surface-muted" />
        <div className="flex flex-col gap-sm">
          <div className="h-12 w-full rounded-sm bg-light-surface-muted" />
          <div className="h-12 w-full rounded-sm bg-light-surface-muted" />
          <div className="h-12 w-full rounded-sm bg-light-surface-muted" />
          <div className="h-12 w-full rounded-sm bg-light-surface-muted" />
        </div>
      </section>
    </div>
  );
}
