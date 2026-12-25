"use client";

import { useActionState } from "react";

import { changePasswordAction, type LoginState } from "@/lib/actions/auth";

const initialState: LoginState = null;
const fieldClass =
  "h-11 w-full rounded-sm border border-light-outline-variant bg-light-surface-card px-md font-body text-body-md text-light-on-surface focus:border-secondary focus:ring-1 focus:ring-secondary";
const labelClass = "flex flex-col gap-xs font-label text-label-md text-light-on-surface";

export function ChangePasswordForm() {
  const [state, formAction, pending] = useActionState(
    changePasswordAction,
    initialState,
  );

  return (
    <form action={formAction} className="flex w-full flex-col gap-lg">
      <label className={labelClass}>
        Current password
        <input name="current_password" type="password" autoComplete="current-password" required className={fieldClass} />
      </label>
      <label className={labelClass}>
        New password
        <input name="new_password" type="password" autoComplete="new-password" required minLength={8} className={fieldClass} />
      </label>
      <label className={labelClass}>
        Confirm new password
        <input name="confirm_password" type="password" autoComplete="new-password" required minLength={8} className={fieldClass} />
      </label>

      {state?.error ? (
        <p role="alert" className="rounded-sm bg-error-container px-md py-sm font-body text-body-sm text-on-error-container">
          {state.error}
        </p>
      ) : null}

      <button
        type="submit"
        disabled={pending}
        className="inline-flex h-11 w-full items-center justify-center rounded-sm bg-secondary px-lg font-label text-label-lg text-on-secondary transition-colors hover:bg-secondary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
      >
        {pending ? "Saving…" : "Change password"}
      </button>
    </form>
  );
}
