"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import type { UserSummary } from "@/lib/api-types";
import { initials } from "@/lib/format";
import { navItems, SHOP_NAME, type NavItem } from "@/lib/navigation";

type SidebarProps = {
  user: UserSummary;
  syncConflicts?: number;
  unreadNotifications?: number;
};

function useNavState(pathname: string) {
  const [navTarget, setNavTarget] = useState<{ from: string; to: string } | null>(
    null,
  );
  // Automatically clear the pending state as soon as Next.js updates pathname.
  const pendingHref =
    navTarget && navTarget.from === pathname ? navTarget.to : null;
  return { pendingHref, setNavTarget };
}

function isItemCurrent(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

function itemBadge(
  item: NavItem,
  syncConflicts: number,
  unreadNotifications: number,
): string | undefined {
  if (item.href === "/sync" && syncConflicts > 0) return String(syncConflicts);
  if (item.href === "/notifications" && unreadNotifications > 0) {
    return String(unreadNotifications);
  }
  return item.badge;
}

function roleLabelFor(user: UserSummary): string {
  return user.is_owner ? "Owner" : user.role.replace(/_/g, " ");
}

/**
 * Responsive left navigation.
 * - Mobile (<768px): hidden; the mobile drawer in `DashboardShell` takes over.
 * - Tablet (768-1023px): 72px icon-only rail with accessible labels/tooltips.
 * - Desktop (>=1024px): 240px sidebar, collapsible to the 72px icon rail.
 */
export function Sidebar({
  user,
  syncConflicts = 0,
  unreadNotifications = 0,
}: SidebarProps) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const { pendingHref, setNavTarget } = useNavState(pathname);
  const roleLabel = roleLabelFor(user);

  // Labels are always hidden on the tablet rail and follow the collapse state on desktop.
  const labelClass = collapsed ? "hidden" : "hidden lg:inline";

  return (
    <aside
      aria-label="Sidebar navigation"
      className={`sticky top-0 hidden h-screen shrink-0 flex-col justify-between self-start overflow-x-hidden overflow-y-auto scrollbar-thin bg-primary text-on-primary transition-[width] duration-state-change md:flex md:w-sidebar-collapsed ${
        collapsed ? "lg:w-sidebar-collapsed" : "lg:w-sidebar"
      }`}
    >
      <div className="min-w-0">
        <div
          className={`flex h-16 items-center border-b border-on-primary/10 ${
            collapsed
              ? "justify-center px-sm"
              : "justify-center px-sm lg:justify-between lg:px-lg"
          }`}
        >
          {collapsed ? null : (
            <Link
              href="/dashboard"
              aria-label={`${SHOP_NAME} dashboard`}
              className="flex min-w-0 items-center gap-sm rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary"
            >
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-sm bg-secondary text-on-secondary">
                <span
                  className="material-symbols-outlined text-[20px]"
                  aria-hidden="true"
                >
                  storefront
                </span>
              </span>
              <span
                className={`${labelClass} whitespace-nowrap font-headline text-title-md text-on-primary`}
              >
                Smart Retail
              </span>
            </Link>
          )}
          <button
            type="button"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setCollapsed((value) => !value)}
            className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-sm text-on-primary/70 hover:bg-on-primary/10 hover:text-on-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary lg:inline-flex"
          >
            <span
              className="material-symbols-outlined text-[18px]"
              aria-hidden="true"
            >
              {collapsed ? "dock_to_right" : "dock_to_left"}
            </span>
          </button>
        </div>

        <nav aria-label="Primary navigation" className="flex flex-col gap-xs p-sm">
          {navItems.map((item) => {
            const isCurrent = isItemCurrent(pathname, item.href);
            const isPending = pendingHref === item.href && !isCurrent;
            const active = isCurrent || isPending;
            const badge = itemBadge(item, syncConflicts, unreadNotifications);
            return (
              <Link
                key={item.href}
                href={item.href}
                prefetch={true}
                aria-label={item.label}
                aria-current={isCurrent ? "page" : undefined}
                title={item.label}
                onClick={() => {
                  if (!isCurrent) setNavTarget({ from: pathname, to: item.href });
                }}
                className={`relative flex min-h-11 items-center rounded-sm py-sm font-body text-label-lg transition-colors duration-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary ${
                  collapsed
                    ? "justify-center px-sm"
                    : "justify-center px-sm lg:justify-between lg:gap-sm lg:px-md"
                } ${
                  active
                    ? "bg-on-primary/15 text-on-primary"
                    : "text-on-primary/80 hover:bg-on-primary/10 hover:text-on-primary"
                }`}
              >
                <span className="flex min-w-0 items-center gap-md">
                  <span
                    className="material-symbols-outlined shrink-0 text-[20px]"
                    aria-hidden="true"
                  >
                    {item.icon}
                  </span>
                  <span className={`${labelClass} whitespace-nowrap`}>
                    {item.label}
                  </span>
                </span>
                {isPending ? (
                  <span
                    aria-hidden="true"
                    className={`${
                      collapsed ? "absolute right-1.5 top-1.5" : "absolute right-1.5 top-1.5 lg:static"
                    } h-3.5 w-3.5 shrink-0 animate-spin rounded-full border-2 border-on-primary/40 border-t-on-primary`}
                  />
                ) : badge ? (
                  <span
                    className={`${
                      collapsed ? "hidden" : "hidden lg:inline-flex"
                    } shrink-0 items-center justify-center rounded-full bg-accent px-sm py-xs font-mono text-mono-sm text-on-accent`}
                  >
                    {badge}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-on-primary/10 p-sm lg:p-md">
        <div
          className={`flex items-center gap-md ${
            collapsed ? "justify-center" : "justify-center lg:justify-start"
          }`}
        >
          <div
            title={`${user.full_name} · ${roleLabel}`}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-secondary font-headline text-title-sm text-on-secondary"
          >
            {initials(user.full_name)}
          </div>
          <div
            className={`${collapsed ? "hidden" : "hidden lg:block"} min-w-0`}
          >
            <p className="truncate font-body text-title-sm text-on-primary">
              {SHOP_NAME}
            </p>
            <p className="truncate font-body text-body-sm text-on-primary/70">
              {user.full_name} · {roleLabel}
            </p>
          </div>
        </div>
      </div>
    </aside>
  );
}

/**
 * Full-label navigation rendered inside the mobile drawer below 768px.
 * Every link closes the drawer after navigation.
 */
export function MobileSidebar({
  user,
  syncConflicts = 0,
  unreadNotifications = 0,
  onNavigate,
  onClose,
}: SidebarProps & {
  onNavigate: () => void;
  onClose: () => void;
}) {
  const pathname = usePathname();
  const { pendingHref, setNavTarget } = useNavState(pathname);
  const roleLabel = roleLabelFor(user);

  return (
    <div className="flex h-full min-h-0 flex-col justify-between bg-primary text-on-primary">
      <div className="flex min-h-0 flex-1 flex-col">
        <div className="flex h-16 shrink-0 items-center justify-between gap-sm border-b border-on-primary/10 px-md">
          <Link
            href="/dashboard"
            onClick={onNavigate}
            aria-label={`${SHOP_NAME} dashboard`}
            className="flex min-w-0 items-center gap-sm rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary"
          >
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-sm bg-secondary text-on-secondary">
              <span
                className="material-symbols-outlined text-[20px]"
                aria-hidden="true"
              >
                storefront
              </span>
            </span>
            <span className="whitespace-nowrap font-headline text-title-md text-on-primary">
              Smart Retail
            </span>
          </Link>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-sm text-on-primary/80 hover:bg-on-primary/10 hover:text-on-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary"
          >
            <span
              className="material-symbols-outlined text-[22px]"
              aria-hidden="true"
            >
              close
            </span>
          </button>
        </div>

        <nav
          aria-label="Mobile primary navigation"
          className="flex min-h-0 flex-1 flex-col gap-xs overflow-y-auto p-sm scrollbar-thin"
        >
          {navItems.map((item) => {
            const isCurrent = isItemCurrent(pathname, item.href);
            const isPending = pendingHref === item.href && !isCurrent;
            const active = isCurrent || isPending;
            const badge = itemBadge(item, syncConflicts, unreadNotifications);
            return (
              <Link
                key={item.href}
                href={item.href}
                prefetch={true}
                aria-current={isCurrent ? "page" : undefined}
                onClick={() => {
                  onNavigate();
                  if (!isCurrent) setNavTarget({ from: pathname, to: item.href });
                }}
                className={`flex min-h-12 items-center justify-between gap-sm rounded-sm px-md py-sm font-body text-label-lg transition-colors duration-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary ${
                  active
                    ? "bg-on-primary/15 text-on-primary"
                    : "text-on-primary/80 hover:bg-on-primary/10 hover:text-on-primary"
                }`}
              >
                <span className="flex min-w-0 items-center gap-md">
                  <span
                    className="material-symbols-outlined shrink-0 text-[20px]"
                    aria-hidden="true"
                  >
                    {item.icon}
                  </span>
                  <span className="whitespace-nowrap">{item.label}</span>
                </span>
                {isPending ? (
                  <span
                    aria-hidden="true"
                    className="h-3.5 w-3.5 shrink-0 animate-spin rounded-full border-2 border-on-primary/40 border-t-on-primary"
                  />
                ) : badge ? (
                  <span className="inline-flex shrink-0 items-center justify-center rounded-full bg-accent px-sm py-xs font-mono text-mono-sm text-on-accent">
                    {badge}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="shrink-0 border-t border-on-primary/10 p-md">
        <div className="flex items-center gap-md">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-secondary font-headline text-title-sm text-on-secondary">
            {initials(user.full_name)}
          </div>
          <div className="min-w-0">
            <p className="truncate font-body text-title-sm text-on-primary">
              {SHOP_NAME}
            </p>
            <p className="truncate font-body text-body-sm text-on-primary/70">
              {user.full_name} · {roleLabel}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
