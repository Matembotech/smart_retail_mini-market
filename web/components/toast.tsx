"use client";

import React, { useCallback, useMemo, useRef, useState } from "react";

export type ToastType = "success" | "error" | "info";

export type Toast = {
  id: string;
  type: ToastType;
  message: string;
  duration?: number;
};

type ToastContextType = {
  toast: (message: string, type?: ToastType, duration?: number) => void;
  dismiss: (id: string) => void;
  toasts: Toast[];
};

const TOAST_LIMIT = 5;

function genId() {
  return Math.random().toString(36).slice(2, 11);
}

export function ToastProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const toast = useCallback(
    (message: string, type: ToastType = "info", duration = 4000) => {
      const id = genId();
      const newToast: Toast = { id, type, message, duration };
      setToasts((existing) => {
        const updated = [newToast, ...existing].slice(0, TOAST_LIMIT);
        return updated;
      });
      if (duration > 0) {
        setTimeout(() => {
          setToasts((existing) => existing.filter((t) => t.id !== id));
        }, duration);
      }
      return id;
    },
    [],
  );

  const dismiss = useCallback((id: string) => {
    setToasts((existing) => existing.filter((t) => t.id !== id));
  }, []);

  const value = useMemo(
    () => ({ toast, dismiss, toasts }),
    [toast, dismiss, toasts],
  );

  return (
    <toastContext.Provider value={value}>
      {children}
      <div className="fixed top-5 right-5 z-50 flex flex-col gap-sm pointer-events-none">
        {toasts.map((t) => {
          const typeConfig = t.type === "success" ? {
            border: "border-success",
            bg: "bg-success-container",
            text: "text-on-success-container",
            icon: "check_circle",
          } : t.type === "error" ? {
            border: "border-error",
            bg: "bg-error-container",
            text: "text-on-error-container",
            icon: "error",
          } : {
            border: "border-primary",
            bg: "bg-primary-container",
            text: "text-on-primary-container",
            icon: "info",
          };
          return (
            <div
              key={t.id}
              className={`pointer-events-auto flex items-start gap-sm rounded-sm border px-md py-sm shadow-lg font-body text-body-sm min-w-[300px] ${typeConfig.border} ${typeConfig.bg} ${typeConfig.text}`}
            >
              <span
                className="material-symbols-outlined text-[16px] mt-px shrink-0"
                aria-hidden="true"
              >
                {typeConfig.icon}
              </span>
              <p className="flex-1">{t.message}</p>
              <button
                type="button"
                onClick={() => dismiss(t.id)}
                className="ml-sm inline-flex items-center justify-center w-5 h-5 rounded-sm text-current hover:bg-current/10"
              >
                <span className="material-symbols-outlined text-[14px]" aria-hidden="true">
                  close
                </span>
              </button>
            </div>
          );
        })}
      </div>
    </toastContext.Provider>
  );
}

const toastContext = React.createContext<ToastContextType | undefined>(
  undefined,
);

export function useToast() {
  const ctx = React.useContext(toastContext);
  if (!ctx) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return ctx;
}
