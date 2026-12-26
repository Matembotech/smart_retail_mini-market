"use client";

import { useActionState, useEffect, useRef, useState } from "react";

import { saleSensitiveAction, type SaleActionState } from "@/lib/actions/sales";
import { formatMoney } from "@/lib/format";
import { useToast } from "@/components/toast";

type Payment = { id: string; method: string; status: string; amount: string };
type Sale = { id: string; sale_number: string; status: string; payments: Payment[] };

type Mode = "void" | "refund" | { reconcile: string };

const initialState: SaleActionState = { status: "idle" };
const inputClass =
  "w-full rounded-sm border border-light-outline-variant bg-light-surface px-md py-sm font-body text-body-md text-light-on-surface focus:border-primary focus:ring-1 focus:ring-primary";
const labelClass = "flex flex-col gap-xs font-label text-label-md text-light-on-surface";

function modeLabel(mode: Mode): string {
  if (mode === "void") return "Void sale";
  if (mode === "refund") return "Refund sale";
  return "Reconcile payment";
}

function SensitiveForm({
  mode,
  sale,
  onDone,
}: {
  mode: Mode;
  sale: Sale;
  onDone: () => void;
}) {
  const [state, formAction, pending] = useActionState(
    async (_prev: SaleActionState, formData: FormData) => {
      const result = await saleSensitiveAction(_prev, formData);
      if (result.status === "done") {
        toast(result.message, "success");
      } else if (result.status === "error") {
        toast(result.message, "error");
      }
      return result;
    },
    initialState,
  );
  const { toast } = useToast();

  useEffect(() => {
    if (state.status === "done") onDone();
  }, [state, onDone]);

  const operation = typeof mode === "string" ? mode : "reconcile";

  return (
    <form action={formAction} className="flex flex-col gap-lg p-xl">
      <input type="hidden" name="operation" value={operation} />
      <input type="hidden" name="sale_id" value={sale.id} />
      {typeof mode === "object" ? (
        <input type="hidden" name="payment_id" value={mode.reconcile} />
      ) : null}

      <p className="font-body text-body-sm text-light-on-surface-muted">
        {sale.sale_number} · this action is recorded in the audit trail.
      </p>

      {operation === "reconcile" ? (
        <>
          <label className={labelClass}>
            Outcome
            <select name="payment_status" className={inputClass} defaultValue="confirmed">
              <option value="confirmed">Confirm the payment</option>
              <option value="failed">Mark as failed</option>
            </select>
          </label>
          <label className={labelClass}>
            Provider reference
            <input name="provider_reference" className={inputClass} placeholder="e.g. M-Pesa transaction code" />
          </label>
          <label className={labelClass}>
            Note
            <input name="note" className={inputClass} placeholder="Optional reconciliation note" />
          </label>
        </>
      ) : (
        <>
          <label className={labelClass}>
            Reason *
            <textarea name="reason" rows={2} required className={inputClass} />
          </label>
          <label className="flex items-center gap-sm font-body text-body-md text-light-on-surface">
            <input type="checkbox" name="restock" defaultChecked className="accent-primary" />
            Return the items to stock
          </label>
        </>
      )}

      <label className={labelClass}>
        Your password *
        <input
          name="password"
          type="password"
          autoComplete="current-password"
          required
          className={inputClass}
          placeholder="Re-authenticate to authorise"
        />
      </label>

      {state.status === "error" ? (
        <p role="alert" className="rounded-sm bg-error-container px-md py-sm font-body text-body-sm text-on-error-container">
          {state.message}
        </p>
      ) : null}

      <div className="flex justify-end gap-md">
        <button
          type="button"
          onClick={onDone}
          className="inline-flex items-center rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={pending}
          className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90 disabled:opacity-60"
        >
          {pending ? "Working…" : modeLabel(mode)}
        </button>
      </div>
    </form>
  );
}

/** Void / refund / reconcile controls for one sale row. */
export function SaleActions({ sale }: { sale: Sale }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<Mode | null>(null);
  const [instance, setInstance] = useState(0);

  function open(next: Mode) {
    setMode(next);
    setInstance((value) => value + 1);
    dialogRef.current?.showModal();
  }

  function close() {
    dialogRef.current?.close();
  }

  const pendingPayments = sale.payments.filter((payment) => payment.status === "pending");

  return (
    <>
      <div className="flex items-center justify-end gap-md">
        {sale.status === "completed" ? (
          <>
            <button
              type="button"
              onClick={() => open("refund")}
              className="font-label text-label-md text-primary hover:underline"
            >
              Refund
            </button>
            <button
              type="button"
              onClick={() => open("void")}
              className="font-label text-label-md text-error hover:underline"
            >
              Void
            </button>
          </>
        ) : null}
        {pendingPayments.map((payment) => (
          <button
            key={payment.id}
            type="button"
            onClick={() => open({ reconcile: payment.id })}
            title={`${payment.method} · ${formatMoney(payment.amount)}`}
            className="font-label text-label-md text-accent hover:underline"
          >
            Reconcile
          </button>
        ))}
      </div>

      <dialog
        ref={dialogRef}
        aria-label={mode ? modeLabel(mode) : "Sale action"}
        className="w-full max-w-[448px] rounded-lg border border-light-outline-variant bg-light-surface-card p-0 shadow-xl backdrop:bg-black/40"
      >
        <div className="flex items-center justify-between border-b border-light-outline-variant px-xl py-lg">
          <h2 className="font-headline text-headline-sm text-light-on-surface">
            {mode ? modeLabel(mode) : ""}
          </h2>
          <button
            type="button"
            onClick={close}
            aria-label="Close"
            className="w-8 h-8 rounded-sm inline-flex items-center justify-center text-light-on-surface-muted hover:bg-light-surface-muted"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>
        {mode ? (
          <SensitiveForm key={instance} mode={mode} sale={sale} onDone={close} />
        ) : null}
      </dialog>
    </>
  );
}
