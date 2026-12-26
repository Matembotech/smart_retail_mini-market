/**
 * Server-side client for the Smart Retail Management FastAPI backend.
 *
 * Only import this from Server Components, Server Actions or Route Handlers:
 * the bearer token lives in an httpOnly cookie and never reaches the browser.
 */
import { cookies } from "next/headers";

import { redirect } from "next/navigation";

export const API_BASE =
  process.env.API_BASE_URL ?? "http://127.0.0.1:8000/api/v1";

export const TOKEN_COOKIE = "sr_access_token";
export const REFRESH_COOKIE = "sr_refresh_token";

/** Matches the backend error envelope `{error: {code, message, details}}`. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function getAccessToken(): Promise<string | null> {
  const store = await cookies();
  return store.get(TOKEN_COOKIE)?.value ?? null;
}

export type ApiInit = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  token?: string | null;
  /** Extra headers, e.g. `X-Reauth-Token` for sensitive owner actions. */
  headers?: Record<string, string>;
};

export async function apiFetch<T>(path: string, init: ApiInit = {}): Promise<T> {
  const token = init.token === undefined ? await getAccessToken() : init.token;
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: init.method ?? "GET",
      headers: {
        "content-type": "application/json",
        ...(token ? { authorization: `Bearer ${token}` } : {}),
        ...init.headers,
      },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      0,
      "BACKEND_UNREACHABLE",
      `Cannot reach the backend at ${API_BASE}. Is it running?`,
    );
  }

  if (!response.ok) {
    let code = `HTTP_${response.status}`;
    let message = response.statusText || "Request failed";
    let details: unknown;
    try {
      const payload = (await response.json()) as {
        error?: { code?: string; message?: string; details?: unknown };
      };
      code = payload.error?.code ?? code;
      message = payload.error?.message ?? message;
      details = payload.error?.details;
    } catch {
      // Non-JSON error body; keep the HTTP status text.
    }
    // An expired or revoked session sends the user back to sign in
    // (login requests pass token: null and surface the error instead).
    if (response.status === 401 && token) {
      redirect("/login");
    }
    throw new ApiError(response.status, code, message, details);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
