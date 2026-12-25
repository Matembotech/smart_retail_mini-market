"use client";

import { useActionState } from "react";

import { receivePurchaseAction } from "@/lib/actions/forms";

type ReceiveItem = {
  id: string;
  productName: string;
  unitSymbol: string;
  remaining: string;
};

const initialState = { status: "idle" as const };

export function ReceiveForm({
  purchaseId,
  items,
}: {
  purchaseId: string;
  items: ReceiveItem[];
}) {
  const [state, formAction, pending] = useActionState(receivePurchaseAction, initialState);
  const receivable = items.filter((item) => Number(item.remaining) > 0);

  if (receivable.length === 0) {
    return (
      <p className="font-body text-body-md text-light-on-surface-muted">
        Every item on this order has already been received.
      </p>
    );
  }

  return (
    <form action={formAction} className="flex flex-col gap-lg">
      <input type="hidden" name="purchase_id" value={purchaseId} />
      <div className="overflow-x-auto">
        <table className="w-full text-left font-body text-body-md">
          <thead>
            <tr className="border-b border-light-outline-variant text-light-on-surface-muted font-label text-label-md">
              <th className="py-sm pr-md">Product</th>
              <th className="py-sm pr-md">Remaining</th>
              <th className="py-sm">Receive now</th>
            </tr>
          </thead>
          <tbody>
            {receivable.map((item) => (
              <tr key={item.id} className="border-b border-light-outline-variant last:border-0">
                <td className="py-sm pr-md">{item.productName}</td>
                <td className="py-sm pr-md font-mono text-mono-sm">
                  {item.remaining} {item.unitSymbol}
                </td>
                <td className="py-sm">
                  <input type="hidden" name="purchase_item_id" value={item.id} />
                  <input
                    name={`quantity_${item.id}`}
                    type="number"
                    min="0"
                    step="any"
                    max={item.remaining}
                    defaultValue={item.remaining}
                    aria-label={`Quantity received for ${item.productName}`}
                    className="w-32 rounded-sm border border-light-outline-variant bg-light-surface px-md py-xs font-mono text-mono-sm text-light-on-surface focus:border-primary focus:ring-1 focus:ring-primary"
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <label className="flex flex-col gap-xs font-label text-label-md text-light-on-surface">
        Note
        <input
          name="note"
          placeholder="Optional note for the goods receipt"
          className="rounded-sm border border-light-outline-variant bg-light-surface px-md py-sm font-body text-body-md text-light-on-surface focus:border-primary focus:ring-1 focus:ring-primary"
        />
      </label>

      {state.status === "error" ? (
        <p role="alert" className="rounded-sm bg-error-container px-md py-sm font-body text-body-sm text-on-error-container">
          {state.message}
        </p>
      ) : null}
      {state.status === "done" ? (
        <p className="rounded-sm bg-success-container px-md py-sm font-body text-body-sm text-on-success-container">
          {state.message}
        </p>
      ) : null}

      <div className="flex justify-end">
        <button
          type="submit"
          disabled={pending}
          className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90 disabled:opacity-60"
        >
          {pending ? "Receiving…" : "Receive goods"}
        </button>
      </div>
    </form>
  );
}
