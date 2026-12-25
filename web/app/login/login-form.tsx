"use client";

import { useActionState, useState } from "react";

import { loginAction, type LoginState } from "@/lib/actions/auth";

const initialState: LoginState = null;

const fieldClass =
  "h-11 w-full rounded-sm border border-light-outline-variant bg-light-surface-card pl-2xl pr-md font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-muted focus:border-secondary focus:ring-1 focus:ring-secondary";
const labelClass = "font-label text-label-md text-light-on-surface";

export function LoginForm() {
  const [state, formAction, pending] = useActionState(
    loginAction,
    initialState,
  );
  const [showPassword, setShowPassword] = useState(false);

  return (
    <form action={formAction} className="flex w-full flex-col gap-lg">
      <div className="flex w-full flex-col gap-xs">
        <label htmlFor="identifier" className={labelClass}>
          Username, email or phone
        </label>
        <div className="relative w-full">
          <span
            className="material-symbols-outlined pointer-events-none absolute left-md top-1/2 -translate-y-1/2 text-[18px] text-light-on-surface-muted"
            aria-hidden="true"
          >
            person
          </span>
          <input
            id="identifier"
            name="identifier"
            autoComplete="username"
            required
            className={fieldClass}
          />
        </div>
      </div>

      <div className="flex w-full flex-col gap-xs">
        <label htmlFor="password" className={labelClass}>
          Password
        </label>
        <div className="relative w-full">
          <span
            className="material-symbols-outlined pointer-events-none absolute left-md top-1/2 -translate-y-1/2 text-[18px] text-light-on-surface-muted"
            aria-hidden="true"
          >
            lock
          </span>
          <input
            id="password"
            name="password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            required
            className={`${fieldClass} pr-2xl`}
          />
          <button
            type="button"
            onClick={() => setShowPassword((value) => !value)}
            aria-label={showPassword ? "Hide password" : "Show password"}
            aria-pressed={showPassword}
            className="absolute right-xs top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-sm text-light-on-surface-muted hover:bg-light-surface-muted hover:text-light-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              {showPassword ? "visibility_off" : "visibility"}
            </span>
          </button>
        </div>
      </div>

      {state?.error ? (
        <p
          role="alert"
          className="flex items-start gap-sm rounded-sm bg-error-container px-md py-sm font-body text-body-sm text-on-error-container"
        >
          <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
            error
          </span>
          {state.error}
        </p>
      ) : null}

      <button
        type="submit"
        disabled={pending}
        className="inline-flex h-11 w-full items-center justify-center gap-sm rounded-sm bg-secondary px-lg font-label text-label-lg text-on-secondary transition-colors hover:bg-secondary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
      >
        {pending ? (
          <>
            <span className="material-symbols-outlined animate-spin text-[18px]" aria-hidden="true">
              progress_activity
            </span>
            Signing in…
          </>
        ) : (
          "Sign in"
        )}
      </button>
    </form>
  );
}
