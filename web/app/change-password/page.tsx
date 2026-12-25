import { redirect } from "next/navigation";

import { getAccessToken } from "@/lib/api";
import { ChangePasswordForm } from "./change-password-form";

export const metadata = { title: "Change password · Smart Retail Management" };

/** Reads the session cookie to guard the form. */
export const instant = false;

export default async function ChangePasswordPage() {
  if (!(await getAccessToken())) redirect("/login");

  return (
    <div className="min-h-screen flex items-center justify-center bg-light-surface p-page-margin">
      <div className="flex w-full max-w-[420px] flex-col gap-xl">
        <div className="flex items-center gap-sm">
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

        <section className="w-full rounded-xl border border-light-outline-variant bg-light-surface-card p-xl shadow-sm sm:p-2xl">
          <h1 className="font-headline text-headline-md text-light-on-surface">Change your password</h1>
          <p className="mt-xs mb-xl font-body text-body-md text-light-on-surface-muted">
            For security you must set your own password before using the system.
          </p>
          <ChangePasswordForm />
        </section>
      </div>
    </div>
  );
}
