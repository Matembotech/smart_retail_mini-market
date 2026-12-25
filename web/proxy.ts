import { NextResponse, type NextRequest } from "next/server";

/**
 * Session proxy: keeps the owner signed in by rotating the short-lived access
 * token with the refresh token before pages render.
 *
 * - Valid access token: pass through.
 * - Expired access token + refresh token: call POST /auth/refresh once, set the
 *   rotated cookies on the response, pass through.
 * - Refresh rejected: clear the cookies and send the user to /login.
 * - Already signed in and visiting /login: go to the dashboard.
 */

const API_BASE = process.env.API_BASE_URL ?? "http://127.0.0.1:8000/api/v1";
const TOKEN_COOKIE = "sr_access_token";
const REFRESH_COOKIE = "sr_refresh_token";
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

/** True when the JWT is missing, malformed or expires within 5 seconds. */
function tokenExpired(jwt: string): boolean {
  try {
    const payload = JSON.parse(
      atob(jwt.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")),
    ) as { exp?: number };
    return typeof payload.exp !== "number" || payload.exp * 1000 <= Date.now() + 5000;
  } catch {
    return true;
  }
}

type Rotated = { accessToken: string; refreshToken: string; expiresIn: number; at: number };

/**
 * The backend revokes the session when a refresh token is reused, so parallel
 * requests (page + prefetches) must share one rotation:
 * - `inflight` collapses concurrent refreshes of the same token into one call;
 * - `rotated` serves the result to later requests that still carry the old
 *   cookie until the browser stores the new one.
 */
type RotateResult = Rotated | { unreachable: true } | null;

const inflight = new Map<string, Promise<RotateResult>>();
const rotated = new Map<string, Rotated>();

function rotate(refreshToken: string): Promise<RotateResult> {
  const cached = rotated.get(refreshToken);
  if (cached && Date.now() - cached.at < 60_000) return Promise.resolve(cached);

  let pending = inflight.get(refreshToken);
  if (!pending) {
    pending = (async (): Promise<RotateResult> => {
      try {
        const response = await fetch(`${API_BASE}/auth/refresh`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
        if (!response.ok) return null;
        const data = (await response.json()) as {
          access_token: string;
          refresh_token: string;
          expires_in: number;
        };
        const result: Rotated = {
          accessToken: data.access_token,
          refreshToken: data.refresh_token,
          expiresIn: data.expires_in,
          at: Date.now(),
        };
        rotated.set(refreshToken, result);
        return result;
      } catch {
        return { unreachable: true };
      } finally {
        inflight.delete(refreshToken);
      }
    })();
    inflight.set(refreshToken, pending);
  }
  return pending;
}

export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const token = request.cookies.get(TOKEN_COOKIE)?.value;
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;

  const signedIn = Boolean(token) && !tokenExpired(token ?? "");

  if (pathname === "/login") {
    return signedIn
      ? NextResponse.redirect(new URL("/dashboard", request.url))
      : NextResponse.next();
  }

  if (signedIn) return NextResponse.next();

  // Route prefetches must not race the refresh rotation (reuse detection would
  // revoke the session); the real navigation refreshes the token instead.
  const isPrefetch =
    request.headers.get("next-router-prefetch") === "1" ||
    request.headers.get("purpose") === "prefetch";

  if (refreshToken && !isPrefetch) {
    const result = await rotate(refreshToken);
    if (result && "unreachable" in result) {
      // Backend down: let the page render its own connection error instead of
      // signing the user out.
      return NextResponse.next();
    }
    if (result) {
      const next = NextResponse.next();
      next.cookies.set(TOKEN_COOKIE, result.accessToken, cookieOptions(result.expiresIn));
      next.cookies.set(REFRESH_COOKIE, result.refreshToken, cookieOptions(THIRTY_DAYS));
      return next;
    }

    const next = NextResponse.redirect(new URL("/login", request.url));
    next.cookies.delete(TOKEN_COOKIE);
    next.cookies.delete(REFRESH_COOKIE);
    return next;
  }

  if (token) {
    // Expired token and nothing to refresh it with: drop it and sign in again.
    const next = NextResponse.redirect(new URL("/login", request.url));
    next.cookies.delete(TOKEN_COOKIE);
    return next;
  }

  return NextResponse.redirect(new URL("/login", request.url));
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
