/**
 * Server-side cached fetch wrapper using React.cache().
 *
 * Wraps apiFetch so that within a single request the same path is only fetched
 * once, even when multiple server components (layout, pages, server actions)
    *   ask for it. This prevents repeated /me round-trips on every navigation.
 */
import { cache } from "react";

import { apiFetch } from "./api";
import type { ApiInit } from "./api";

export const cachedApiFetch = cache(
  <T>(path: string, init?: ApiInit) => apiFetch<T>(path, init),
);
