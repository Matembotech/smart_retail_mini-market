"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import {
  ApiError,
  apiFetch,
  REFRESH_COOKIE,
  TOKEN_COOKIE,
} from "@/lib/api";
import type { AuthTokenResponse } from "@/lib/api-types";

export type LoginState = { error: string } | null;

const THIRTY_DAYS = 60 * 60 * 24 * 30;

function cookieOptions(maxAge: number) {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge,
  };
}

export async function loginAction(
  _previous: LoginState,
  formData: FormData,
): Promise<LoginState> {
  const identifier = String(formData.get("identifier") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  if (!identifier || !password) {
    return { error: "Enter your username, email or phone and your password." };
  }

  let result: AuthTokenResponse;
  try {
    result = await apiFetch<AuthTokenResponse>("/auth/login", {
      method: "POST",
      token: null,
      body: {
        identifier,
        password,
        device_info: "Smart Retail web dashboard",
      },
    });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message };
    return { error: "Unexpected error. Please try again." };
  }

  const store = await cookies();
  store.set(TOKEN_COOKIE, result.access_token, cookieOptions(result.expires_in));
  store.set(REFRESH_COOKIE, result.refresh_token, cookieOptions(THIRTY_DAYS));
  redirect(result.user.must_change_password ? "/change-password" : "/dashboard");
}

/** Changes the signed-in user's password (mandatory after a temporary credential). */
export async function changePasswordAction(
  _previous: LoginState,
  formData: FormData,
): Promise<LoginState> {
  const current = String(formData.get("current_password") ?? "");
  const next = String(formData.get("new_password") ?? "");
  const confirm = String(formData.get("confirm_password") ?? "");
  if (!current || !next) return { error: "Fill in your current and new password." };
  if (next.length < 8) return { error: "The new password must be at least 8 characters." };
  if (next !== confirm) return { error: "The new passwords do not match." };

  let result: AuthTokenResponse;
  try {
    result = await apiFetch<AuthTokenResponse>("/auth/change-password", {
      method: "POST",
      body: { current_password: current, new_password: next },
    });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message };
    return { error: "Unexpected error. Please try again." };
  }

  const store = await cookies();
  store.set(TOKEN_COOKIE, result.access_token, cookieOptions(result.expires_in));
  store.set(REFRESH_COOKIE, result.refresh_token, cookieOptions(THIRTY_DAYS));
  redirect("/dashboard");
}

export async function logoutAction(): Promise<void> {
  const store = await cookies();
  const token = store.get(TOKEN_COOKIE)?.value;
  if (token) {
    try {
      await apiFetch("/auth/logout", { method: "POST", token });
    } catch {
      // Best effort: local sign-out always succeeds.
    }
  }
  store.delete(TOKEN_COOKIE);
  store.delete(REFRESH_COOKIE);
  redirect("/login");
}
