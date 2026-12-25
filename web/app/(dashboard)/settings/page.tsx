import Link from "next/link";

import { apiFetch } from "@/lib/api";
import type { UserSummary } from "@/lib/api-types";
import { initials } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Settings · Smart Retail Management" };

const fieldClass =
  "rounded-sm border border-light-outline-variant bg-light-surface px-md py-sm font-body text-body-md text-light-on-surface w-full";

export default async function SettingsPage() {
  const user = await apiFetch<UserSummary>("/me");

  return (
    <>
      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
        <header className="border-b border-light-outline-variant pb-md">
          <h1 className="font-headline text-headline-sm text-light-on-surface">Your account</h1>
          <p className="font-body text-body-sm text-light-on-surface-muted">
            Details of the signed-in owner, read from the backend.
          </p>
        </header>

        <div className="flex items-center gap-md">
          <span className="w-12 h-12 rounded-full bg-primary text-on-primary font-headline text-title-md flex items-center justify-center">
            {initials(user.full_name)}
          </span>
          <div>
            <p className="font-headline text-title-md text-light-on-surface">{user.full_name}</p>
            <p className="font-body text-body-sm text-light-on-surface-muted capitalize">
              {user.role.replace(/_/g, " ")}
              {user.username ? ` · @${user.username}` : ""}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-lg">
          <label className="flex flex-col gap-xs font-label text-label-md text-light-on-surface">
            Email
            <input readOnly value={user.email ?? "—"} className={fieldClass} />
          </label>
          <label className="flex flex-col gap-xs font-label text-label-md text-light-on-surface">
            Phone
            <input readOnly value={user.phone ?? "—"} className={fieldClass} />
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-md border-t border-light-outline-variant pt-md">
          <Link
            href="/change-password"
            className="inline-flex items-center gap-xs rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              lock_reset
            </span>
            Change password
          </Link>
          <p className="font-body text-body-sm text-light-on-surface-muted">
            Profile edits (name, email, phone) are handled in the Smart Retail POS app.
          </p>
        </div>
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-lg">
        <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
          <h2 className="font-headline text-headline-sm text-light-on-surface">Interface preferences</h2>
          <label className="flex flex-col gap-xs font-label text-label-md text-light-on-surface">
            Language
            <select className={fieldClass} defaultValue="en">
              <option value="en">English (EN)</option>
              <option value="sw">Kiswahili (SW)</option>
            </select>
          </label>
          <div className="flex flex-col gap-xs font-label text-label-md text-light-on-surface">
            Theme
            <div className="flex gap-md">
              <button
                type="button"
                className="flex-1 rounded-sm border-2 border-primary bg-primary-tint px-md py-sm font-label text-label-md text-primary"
              >
                Light (Default)
              </button>
              <button
                type="button"
                className="flex-1 rounded-sm border border-light-outline-variant px-md py-sm font-label text-label-md text-light-on-surface-muted"
              >
                Dark
              </button>
            </div>
          </div>
        </section>

        <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
          <h2 className="font-headline text-headline-sm text-light-on-surface">Regional defaults (read-only)</h2>
          <label className="flex flex-col gap-xs font-label text-label-md text-light-on-surface">
            Timezone
            <input readOnly value="Africa/Dar_es_Salaam (EAT, UTC+3)" className={`${fieldClass} bg-light-surface-muted`} />
          </label>
          <label className="flex flex-col gap-xs font-label text-label-md text-light-on-surface">
            Currency
            <input readOnly value="Tanzanian Shilling (TZS 12,500)" className={`${fieldClass} bg-light-surface-muted`} />
          </label>
        </section>
      </div>
    </>
  );
}
