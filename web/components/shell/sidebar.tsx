"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import type { UserSummary } from "@/lib/api-types";
import { initials } from "@/lib/format";
import { navItems, SHOP_NAME } from "@/lib/navigation";

/**
 * Fixed left navigation: 240px on xl screens, collapsing to a 72px icon rail.
 * Mirrors the Stitch reference sidebar (screens/web-dashboard).
 */
export function Sidebar({
  user,
  syncConflicts = 0,
  unreadNotifications = 0,
}: {
  user: UserSummary;
  syncConflicts?: number;
  unreadNotifications?: number;
}) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [navTarget, setNavTarget] = useState<{ from: string; to: string } | null>(
    null,
  );
  // Automatically clear the pending state as soon as Next.js updates pathname.
  const pendingHref =
    navTarget && navTarget.from === pathname ? navTarget.to : null;

  const labelClass = collapsed ? "hidden" : "hidden xl:inline";
  const roleLabel = user.is_owner ? "Owner" : user.role.replace(/_/g, " ");

  return (
    <aside
      className={`sticky top-0 self-start h-screen shrink-0 bg-primary text-on-primary flex flex-col justify-between overflow-y-auto overflow-x-hidden scrollbar-thin transition-[width] duration-state-change ${
        collapsed ? "w-sidebar-collapsed" : "w-sidebar-collapsed xl:w-sidebar"
      }`}
    >
      <div>
        <div
          className={`h-16 flex items-center border-b border-on-primary/10 ${
            collapsed ? "justify-center px-sm" : "justify-between px-md xl:px-lg"
          }`}
        >
          {collapsed ? null : (
            <Link
              href="/dashboard"
              className="flex items-center gap-sm rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary"
            >
              <span className="w-9 h-9 rounded-sm bg-secondary text-on-secondary flex items-center justify-center shrink-0">
                <span
                  className="material-symbols-outlined text-[20px]"
                  aria-hidden="true"
                >
                  storefront
                </span>
              </span>
              <span
                className={`${labelClass} font-headline text-title-md text-on-primary whitespace-nowrap`}
              >
                Smart Retail
              </span>
            </Link>
          )}
          <button
            type="button"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            title="Collapse or expand sidebar"
            onClick={() => setCollapsed((value) => !value)}
            className={`${collapsed ? "inline-flex" : "hidden xl:inline-flex"} items-center justify-center w-8 h-8 rounded-sm text-on-primary/70 hover:text-on-primary hover:bg-on-primary/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary`}
          >
            <span
              className="material-symbols-outlined text-[18px]"
              aria-hidden="true"
            >
              {collapsed ? "dock_to_right" : "dock_to_left"}
            </span>
          </button>
        </div>

        <nav aria-label="Primary navigation" className="p-sm flex flex-col gap-xs">
          {navItems.map((item) => {
            const isCurrent =
              pathname === item.href || pathname.startsWith(`${item.href}/`);
            const isPending = pendingHref === item.href && !isCurrent;
            const active = isCurrent || isPending;
            // Dynamic badges: Sync conflicts and unread notifications.
            const dynamicBadge =
              item.href === "/sync"
                ? syncConflicts > 0
                  ? String(syncConflicts)
                  : undefined
                : item.href === "/notifications"
                  ? unreadNotifications > 0
                    ? String(unreadNotifications)
                    : undefined
                  : undefined;
            return (
              <Link
                key={item.href}
                href={item.href}
                prefetch={true}
                onClick={() => {
                  if (!isCurrent) setNavTarget({ from: pathname, to: item.href });
                }}
                aria-current={isCurrent ? "page" : undefined}
                title={collapsed ? item.label : undefined}
                className={`flex items-center rounded-sm px-md py-sm font-body text-label-lg transition-colors duration-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary ${
                  dynamicBadge || item.badge || isPending
                    ? "justify-between gap-sm"
                    : "gap-md"
                } ${
                  active
                    ? "bg-on-primary/15 text-on-primary"
                    : "text-on-primary/80 hover:bg-on-primary/10 hover:text-on-primary"
                }`}
              >
                <span className="flex items-center gap-md">
                  <span
                    className="material-symbols-outlined text-[20px] shrink-0"
                    aria-hidden="true"
                  >
                    {item.icon}
                  </span>
                  <span className={labelClass}>{item.label}</span>
                </span>
                {isPending ? (
                  <span
                    aria-hidden="true"
                    className="w-3.5 h-3.5 rounded-full border-2 border-on-primary/40 border-t-on-primary animate-spin shrink-0"
                  />
                ) : dynamicBadge || item.badge ? (
                  <span
                    className={`${collapsed ? "hidden" : "hidden xl:inline-flex"} items-center justify-center px-sm py-xs rounded-full bg-accent text-on-accent font-mono text-mono-sm`}
                  >
                    {dynamicBadge || item.badge}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="p-md border-t border-on-primary/10">
        <div className="flex items-center gap-md">
          <div className="w-9 h-9 rounded-full bg-secondary text-on-secondary flex items-center justify-center font-headline text-title-sm shrink-0">
            {initials(user.full_name)}
          </div>
          <div className={`${collapsed ? "hidden" : "hidden xl:block"} min-w-0`}>
            <p className="font-body text-title-sm text-on-primary truncate">
              {SHOP_NAME}
            </p>
            <p className="font-body text-body-sm text-on-primary/70 truncate">
              {user.full_name} · {roleLabel}
            </p>
          </div>
        </div>
      </div>
    </aside>
  );
}
