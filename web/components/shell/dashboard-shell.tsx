"use client";

import { useEffect, useRef, useState } from "react";

import type { UserSummary } from "@/lib/api-types";
import { ToastProvider } from "@/components/toast";

import { MobileSidebar, Sidebar } from "./sidebar";
import { TopBar } from "./topbar";

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * Client shell that owns the responsive navigation state:
 * - >=768px: sticky sidebar (tablet icon rail / desktop collapsible sidebar).
 * - <768px: off-canvas navigation drawer opened from the header hamburger,
 *   with a backdrop, scroll lock, Escape/focus handling and close-on-navigate.
 */
export function DashboardShell({
  user,
  syncConflicts = 0,
  unreadNotifications = 0,
  children,
}: {
  user: UserSummary;
  syncConflicts?: number;
  unreadNotifications?: number;
  children: React.ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const drawerRef = useRef<HTMLDivElement>(null);

  const closeDrawer = (restoreFocus = true) => {
    setMobileOpen(false);
    if (restoreFocus) menuButtonRef.current?.focus();
  };

  // Lock background scrolling, move focus into the drawer, trap Tab and
  // close on Escape / backdrop while the mobile drawer is open.
  useEffect(() => {
    if (!mobileOpen) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const getFocusable = () => {
      const drawer = drawerRef.current;
      if (!drawer) return [] as HTMLElement[];
      return Array.from(
        drawer.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
      ).filter((element) => element.offsetParent !== null);
    };

    getFocusable()[0]?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setMobileOpen(false);
        menuButtonRef.current?.focus();
        return;
      }
      if (event.key !== "Tab") return;
      const items = getFocusable();
      if (items.length === 0) return;
      const first = items[0]!;
      const last = items[items.length - 1]!;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [mobileOpen]);

  // Close the drawer if the viewport grows past the mobile breakpoint.
  useEffect(() => {
    if (!mobileOpen) return;
    const query = window.matchMedia("(min-width: 768px)");
    const handleChange = (event: MediaQueryListEvent) => {
      if (event.matches) setMobileOpen(false);
    };
    query.addEventListener("change", handleChange);
    return () => query.removeEventListener("change", handleChange);
  }, [mobileOpen]);

  return (
    <div className="flex min-h-screen overflow-x-clip bg-light-surface">
      <Sidebar
        user={user}
        syncConflicts={syncConflicts}
        unreadNotifications={unreadNotifications}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          user={user}
          unreadNotifications={unreadNotifications}
          onOpenMenu={() => setMobileOpen(true)}
          menuOpen={mobileOpen}
          menuButtonRef={menuButtonRef}
        />
        <main className="mx-auto flex w-full min-w-0 max-w-[1440px] flex-1 flex-col gap-lg px-4 py-4 sm:gap-xl sm:px-6 sm:py-6 lg:px-6 lg:py-6 xl:max-w-[1600px] xl:px-8 xl:py-8 2xl:max-w-[1680px]">
          <ToastProvider>{children}</ToastProvider>
        </main>
      </div>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            type="button"
            aria-label="Close navigation menu"
            tabIndex={-1}
            onClick={() => closeDrawer()}
            className="absolute inset-0 h-full w-full cursor-default bg-black/50"
          />
          <div
            id="mobile-navigation-drawer"
            ref={drawerRef}
            role="dialog"
            aria-modal="true"
            aria-label="Navigation menu"
            className="absolute inset-y-0 left-0 flex w-[min(300px,85vw)] max-w-full flex-col overflow-hidden bg-primary shadow-2xl"
          >
            <MobileSidebar
              user={user}
              syncConflicts={syncConflicts}
              unreadNotifications={unreadNotifications}
              onNavigate={() => setMobileOpen(false)}
              onClose={() => closeDrawer()}
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}
