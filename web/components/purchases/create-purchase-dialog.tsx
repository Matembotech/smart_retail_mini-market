"use client";

import Link from "next/link";
import { useActionState, useRef, useState } from "react";

import type { FormState } from "@/components/action-dialog";
import { createPurchaseAction } from "@/lib/actions/forms";
import { formatMoney } from "@/lib/format";

type SupplierOption = { id: string; name: string };
type ProductOption = {
  id: string;
  name: string;
  baseUnit: string;
  costPrice: string;
};

type Row = {
  key: number;
  productId: string;
  quantity: string;
  unitCost: string;
};

const initialState: FormState = { status: "idle" };

const inputClass =
  "rounded-sm border border-light-outline-variant bg-light-surface px-md py-sm font-body text-body-md text-light-on-surface focus:border-primary focus:ring-1 focus:ring-primary w-full";
const labelClass =
  "flex flex-col gap-xs font-label text-label-md text-light-on-surface";

function newRow(key: number, costPrice = ""): Row {
  return { key, productId: "", quantity: "", unitCost: costPrice };
}

function PurchaseForm({
  suppliers,
  products,
  onClose,
}: {
  suppliers: SupplierOption[];
  products: ProductOption[];
  onClose: () => void;
}) {
  const [state, formAction, pending] = useActionState(
    createPurchaseAction,
    initialState,
  );
  const [rows, setRows] = useState<Row[]>([newRow(0)]);
  const nextKey = useRef(1);

  function updateRow(key: number, patch: Partial<Row>) {
    setRows((current) =>
      current.map((row) => (row.key === key ? { ...row, ...patch } : row)),
    );
  }

  function handleProductChange(row: Row, productId: string) {
    const product = products.find((item) => item.id === productId);
    const previous = products.find((item) => item.id === row.productId);
    const keepCost =
      row.unitCost !== "" && row.unitCost !== (previous?.costPrice ?? "");
    updateRow(row.key, {
      productId,
      quantity: row.quantity || (product ? "1" : ""),
      unitCost: keepCost ? row.unitCost : (product?.costPrice ?? ""),
    });
  }

  function addRow() {
    const key = nextKey.current;
    nextKey.current += 1;
    setRows((current) => [...current, newRow(key)]);
  }

  function removeRow(key: number) {
    setRows((current) =>
      current.length === 1
        ? [newRow(nextKey.current++)]
        : current.filter((row) => row.key !== key),
    );
  }

  const orderTotal = rows.reduce((sum, row) => {
    const quantity = Number(row.quantity);
    const cost = Number(row.unitCost);
    if (!row.productId || !Number.isFinite(quantity) || !Number.isFinite(cost)) {
      return sum;
    }
    return sum + quantity * cost;
  }, 0);

  if (suppliers.length === 0 || products.length === 0) {
    return (
      <div className="flex flex-col gap-lg p-xl">
        <p className="rounded-sm bg-warning-container px-md py-sm font-body text-body-md text-on-warning-container">
          {suppliers.length === 0
            ? "Add a supplier before creating a purchase order."
            : "Add at least one product before creating a purchase order."}
        </p>
        <div className="flex justify-end gap-md">
          {suppliers.length === 0 ? (
            <Link
              href="/suppliers"
              className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90"
            >
              Go to suppliers
            </Link>
          ) : (
            <Link
              href="/products"
              className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90"
            >
              Go to products
            </Link>
          )}
          <button
            type="button"
            onClick={onClose}
            className="inline-flex items-center rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
          >
            Close
          </button>
        </div>
      </div>
    );
  }

  return (
    <form action={formAction} className="flex flex-col gap-lg p-xl">
      <label className={labelClass}>
        Supplier *
        <select name="supplier_id" defaultValue="" className={inputClass}>
          <option value="">Select a supplier…</option>
          {suppliers.map((supplier) => (
            <option key={supplier.id} value={supplier.id}>
              {supplier.name}
            </option>
          ))}
        </select>
      </label>

      <fieldset className="flex flex-col gap-md">
        <legend className="font-label text-label-md text-light-on-surface">
          Order items
        </legend>
        {rows.map((row, index) => {
          const quantity = Number(row.quantity);
          const cost = Number(row.unitCost);
          const lineTotal =
            row.productId && Number.isFinite(quantity) && Number.isFinite(cost)
              ? quantity * cost
              : 0;
          return (
            <div
              key={row.key}
              className="grid grid-cols-12 gap-sm items-end rounded-sm border border-light-outline-variant p-md"
            >
              <label className="col-span-12 sm:col-span-5 flex flex-col gap-xs font-label text-label-sm text-light-on-surface">
                Product {index + 1}
                <select
                  name="item_product_id"
                  value={row.productId}
                  onChange={(event) => handleProductChange(row, event.target.value)}
                  className={inputClass}
                >
                  <option value="">Select product…</option>
                  {products.map((product) => (
                    <option key={product.id} value={product.id}>
                      {product.name} ({product.baseUnit})
                    </option>
                  ))}
                </select>
              </label>
              <label className="col-span-4 sm:col-span-2 flex flex-col gap-xs font-label text-label-sm text-light-on-surface">
                Qty
                <input
                  name="item_quantity"
                  type="number"
                  min="0"
                  step="any"
                  value={row.quantity}
                  onChange={(event) =>
                    updateRow(row.key, { quantity: event.target.value })
                  }
                  className={inputClass}
                />
              </label>
              <label className="col-span-5 sm:col-span-3 flex flex-col gap-xs font-label text-label-sm text-light-on-surface">
                Unit cost (TZS)
                <input
                  name="item_unit_cost"
                  type="number"
                  min="0"
                  step="0.01"
                  value={row.unitCost}
                  onChange={(event) =>
                    updateRow(row.key, { unitCost: event.target.value })
                  }
                  className={inputClass}
                />
              </label>
              <div className="col-span-2 sm:col-span-2 flex items-center justify-between gap-xs sm:justify-end">
                <span className="font-mono text-mono-sm text-light-on-surface-muted hidden sm:inline">
                  {formatMoney(lineTotal)}
                </span>
                <button
                  type="button"
                  onClick={() => removeRow(row.key)}
                  aria-label={`Remove item ${index + 1}`}
                  className="w-8 h-8 rounded-sm inline-flex items-center justify-center text-light-on-surface-muted hover:bg-light-surface-muted"
                >
                  <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                    delete
                  </span>
                </button>
              </div>
            </div>
          );
        })}
        <div className="flex flex-wrap items-center justify-between gap-md">
          <button
            type="button"
            onClick={addRow}
            className="inline-flex items-center gap-xs rounded-sm border border-light-outline-variant px-md py-xs font-label text-label-md text-light-on-surface hover:bg-light-surface-muted"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              add
            </span>
            Add item
          </button>
          <p className="font-mono text-mono-md text-light-on-surface">
            Total: {formatMoney(orderTotal)}
          </p>
        </div>
      </fieldset>

      <label className={labelClass}>
        Notes
        <textarea
          name="notes"
          rows={2}
          placeholder="Optional note for the supplier"
          className={inputClass}
        />
      </label>

      {state.status === "error" ? (
        <p
          role="alert"
          className="rounded-sm bg-error-container px-md py-sm font-body text-body-sm text-on-error-container"
        >
          {state.message}
        </p>
      ) : null}

      <div className="flex justify-end gap-md">
        <button
          type="button"
          onClick={onClose}
          className="inline-flex items-center rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={pending}
          className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90 disabled:opacity-60"
        >
          {pending ? "Creating…" : "Create purchase order"}
        </button>
      </div>
    </form>
  );
}

export function CreatePurchaseDialog({
  suppliers,
  products,
}: {
  suppliers: SupplierOption[];
  products: ProductOption[];
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [instance, setInstance] = useState(0);

  function open() {
    setInstance((value) => value + 1);
    dialogRef.current?.showModal();
  }

  function close() {
    dialogRef.current?.close();
  }

  return (
    <>
      <button
        type="button"
        onClick={open}
        className="inline-flex items-center gap-xs rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary"
      >
        <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
          add
        </span>
        New purchase order
      </button>

      <dialog
        ref={dialogRef}
        aria-label="New purchase order"
        className="w-full max-w-[720px] max-h-[90vh] overflow-y-auto rounded-lg border border-light-outline-variant bg-light-surface-card p-0 shadow-xl backdrop:bg-black/40"
      >
        <div className="flex items-center justify-between border-b border-light-outline-variant px-xl py-lg">
          <h2 className="font-headline text-headline-sm text-light-on-surface">
            New purchase order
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
        <PurchaseForm
          key={instance}
          suppliers={suppliers}
          products={products}
          onClose={close}
        />
      </dialog>
    </>
  );
}
