import { LoginForm } from "./login-form";

export const metadata = { title: "Sign in · Smart Retail Management" };

const highlights = [
  { icon: "point_of_sale", text: "Sales, stock and staff in one place" },
  { icon: "inventory_2", text: "Low-stock alerts before you run out" },
  { icon: "verified", text: "Works with the Smart Retail POS app" },
];

const capabilities = [
  { icon: "qr_code_scanner", title: "Barcode & stock", detail: "Instant shelf & warehouse tracking" },
  { icon: "payments", title: "Multi-payment POS", detail: "Cash, mobile money & card reconciliation" },
  { icon: "shield_person", title: "Role-based access", detail: "Owner approvals & full audit trail" },
];

export default function LoginPage() {
  return (
    <div className="min-h-screen bg-light-surface lg:grid lg:grid-cols-[1.05fr_1fr]">
      {/* Branding panel */}
      <aside className="relative hidden overflow-hidden bg-dark-surface lg:flex lg:flex-col lg:p-2xl xl:p-[56px]">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-[0.06]"
          style={{
            backgroundImage:
              "linear-gradient(#fff 1px, transparent 1px), linear-gradient(90deg, #fff 1px, transparent 1px)",
            backgroundSize: "32px 32px",
          }}
        />

        <div className="relative mx-auto flex w-full max-w-[560px] flex-1 flex-col justify-between gap-2xl">
          <div className="flex items-center gap-sm">
            <span className="flex h-10 w-10 items-center justify-center rounded-sm bg-secondary text-on-secondary">
              <span className="material-symbols-outlined text-[22px]" aria-hidden="true">
                storefront
              </span>
            </span>
            <div>
              <p className="font-headline text-title-md text-dark-on-surface">Smart Retail</p>
              <p className="font-body text-body-sm text-dark-on-surface-muted">Management</p>
            </div>
          </div>

          <div className="flex flex-col gap-lg">
            <h1 className="font-headline text-display-lg-mobile text-dark-on-surface xl:text-display-lg">
              Run your shop with confidence.
            </h1>
            <p className="font-body text-body-lg text-dark-on-surface-muted">
              One dashboard for sales, inventory, purchases, expenses and staff —
              built for busy retail counters in Tanzania.
            </p>
            <ul className="flex flex-col gap-sm">
              {highlights.map((highlight) => (
                <li
                  key={highlight.text}
                  className="flex items-center gap-sm font-body text-body-md text-dark-on-surface"
                >
                  <span className="material-symbols-outlined text-[18px] text-secondary" aria-hidden="true">
                    {highlight.icon}
                  </span>
                  {highlight.text}
                </li>
              ))}
            </ul>
          </div>

          <div className="flex flex-col gap-md">
            <div className="rounded-lg border border-white/10 bg-white/5 p-lg">
              <div className="flex items-center justify-between gap-sm">
                <p className="font-label text-label-md text-dark-on-surface-muted">
                  Built for daily shop operations
                </p>
                <span className="rounded-full bg-secondary/20 px-sm py-xs font-label text-label-sm text-secondary">
                  Offline-ready
                </span>
              </div>
              <ul className="mt-md flex flex-col gap-sm">
                {capabilities.map((item) => (
                  <li key={item.title} className="flex items-start gap-sm">
                    <span
                      className="material-symbols-outlined mt-0.5 text-[18px] text-secondary"
                      aria-hidden="true"
                    >
                      {item.icon}
                    </span>
                    <div>
                      <p className="font-label text-label-md text-dark-on-surface">{item.title}</p>
                      <p className="font-body text-body-sm text-dark-on-surface-muted">{item.detail}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
            <p className="font-body text-body-sm text-dark-on-surface-muted">
              TZS pricing · Africa/Dar_es_Salaam · English / Kiswahili
            </p>
          </div>
        </div>
      </aside>

      {/* Sign-in column */}
      <main className="flex min-h-screen flex-col items-center justify-center px-lg py-2xl sm:px-xl lg:min-h-0 lg:px-2xl">
        <div className="flex w-full max-w-[420px] flex-col gap-xl">
          {/* Compact brand header on mobile / tablet */}
          <div className="flex items-center gap-sm lg:hidden">
            <span className="flex h-10 w-10 items-center justify-center rounded-sm bg-secondary text-on-secondary">
              <span className="material-symbols-outlined text-[22px]" aria-hidden="true">
                storefront
              </span>
            </span>
            <div>
              <p className="font-headline text-title-md text-light-on-surface">Smart Retail</p>
              <p className="font-body text-body-sm text-light-on-surface-muted">Management</p>
            </div>
          </div>

          <section
            aria-labelledby="signin-heading"
            className="w-full rounded-xl border border-light-outline-variant bg-light-surface-card p-xl shadow-sm sm:p-2xl"
          >
            <h2
              id="signin-heading"
              className="font-headline text-headline-md text-light-on-surface"
            >
              Welcome back
            </h2>
            <p className="mt-xs mb-xl font-body text-body-md text-light-on-surface-muted">
              Sign in to manage your business.
            </p>
            <LoginForm />
          </section>

          <p className="text-center font-body text-body-sm text-light-on-surface-muted">
            Use the same account as the Smart Retail POS app.
          </p>
        </div>
      </main>
    </div>
  );
}
