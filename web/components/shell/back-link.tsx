"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { MouseEvent } from "react";

/**
 * Dashboard back arrow.
 *
 * Uses real browser history when the user navigated here from another page,
 * and falls back to the section's list route when the detail page was opened
 * directly (so the arrow always leads somewhere useful).
 */
export function BackLink({
  href,
  label,
}: {
  href: string;
  label: string;
}) {
  const router = useRouter();

  function handleClick(event: MouseEvent<HTMLAnchorElement>) {
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    event.preventDefault();
    if (window.history.length > 1) {
      router.back();
    } else {
      router.push(href);
    }
  }

  return (
    <Link
      href={href}
      onClick={handleClick}
      aria-label={`Back to ${label}`}
      className="inline-flex items-center gap-xs rounded-sm px-xs py-xs -mx-xs font-label text-label-md text-light-on-surface-muted hover:bg-light-surface-muted hover:text-light-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
    >
      <span
        className="material-symbols-outlined text-[18px]"
        aria-hidden="true"
      >
        arrow_back
      </span>
      {label}
    </Link>
  );
}
