"use client";

import { useActionState, useRef, useState } from "react";

import { BarcodeSvg } from "@/components/barcode-svg";
import { createProductAction, type AddProductState } from "@/lib/actions/products";
import type { Category, Unit, UnitKind } from "@/lib/api-types";

const initialState: AddProductState = { status: "idle" };

const unitKinds: { value: UnitKind; label: string }[] = [
  { value: "piece", label: "Piece" },
  { value: "pack", label: "Pack" },
  { value: "weight", label: "Weight" },
  { value: "volume", label: "Volume" },
  { value: "length", label: "Length" },
  { value: "other", label: "Other" },
];

const inputClass =
  "rounded-sm border border-light-outline-variant bg-light-surface-card px-md py-sm font-body text-body-md text-light-on-surface focus:border-primary focus:ring-1 focus:ring-primary w-full";
const labelClass = "flex flex-col gap-xs font-label text-label-md text-light-on-surface";

export function AddProductDialog({
  categories,
  units,
}: {
  categories: Category[];
  units: Unit[];
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [state, formAction, pending] = useActionState(
    createProductAction,
    initialState,
  );
  const [instance, setInstance] = useState(0);

  function open() {
    dialogRef.current?.showModal();
  }

  function close() {
    dialogRef.current?.close();
    setInstance((value) => value + 1); // reset the form for the next open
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
        Add product
      </button>

      <dialog
        ref={dialogRef}
        aria-label="Add product"
        className="w-full max-w-[512px] rounded-lg border border-light-outline-variant bg-light-surface-card p-0 shadow-xl backdrop:bg-black/40"
      >
        <div className="flex items-center justify-between border-b border-light-outline-variant px-xl py-lg">
          <h2 className="font-headline text-headline-sm text-light-on-surface">
            Add product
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

        {state.status === "created" ? (
          <div className="flex flex-col gap-lg p-xl">
            <div className="rounded-md bg-success-container px-lg py-md font-body text-body-md text-on-success-container">
              <strong>{state.productName}</strong> was created successfully.
            </div>
            {state.barcode ? (
              <div className="flex flex-col items-center gap-sm rounded-md border border-light-outline-variant p-lg">
                <BarcodeSvg value={state.barcode} />
                <p className="font-body text-body-sm text-light-on-surface-muted">
                  Internal Code 128 barcode · scan it in the POS app
                </p>
              </div>
            ) : (
              <p className="font-body text-body-sm text-light-on-surface-muted">
                No barcode was generated. You can add one from the product page.
              </p>
            )}
            <div className="flex justify-end gap-md">
              <a
                href={`/products/${state.productId}`}
                className="inline-flex items-center rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
              >
                View product
              </a>
              <button
                type="button"
                onClick={close}
                className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90"
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <form key={instance} action={formAction} className="flex flex-col gap-lg p-xl">
            <label className={labelClass}>
              Product name *
              <input name="name" required className={inputClass} />
            </label>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-lg">
              <label className={labelClass}>
                Category
                <select name="category_id" className={inputClass} defaultValue="">
                  <option value="">New category…</option>
                  {categories.map((category) => (
                    <option key={category.id} value={category.id}>
                      {category.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className={labelClass}>
                New category name
                <input name="new_category" className={inputClass} placeholder="e.g. Beverages" />
              </label>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-lg">
              <label className={labelClass}>
                Base unit
                <select name="unit_id" className={inputClass} defaultValue="">
                  <option value="">New unit…</option>
                  {units.map((unit) => (
                    <option key={unit.id} value={unit.id}>
                      {unit.name} ({unit.symbol})
                    </option>
                  ))}
                </select>
              </label>
              <div className="grid grid-cols-2 gap-md">
                <label className={labelClass}>
                  New unit name
                  <input name="new_unit" className={inputClass} placeholder="e.g. Bottle" />
                </label>
                <label className={labelClass}>
                  Kind
                  <select name="new_unit_kind" className={inputClass} defaultValue="piece">
                    {unitKinds.map((kind) => (
                      <option key={kind.value} value={kind.value}>
                        {kind.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-lg">
              <label className={labelClass}>
                Cost price (TZS)
                <input name="cost_price" type="number" min="0" step="0.01" className={inputClass} />
              </label>
              <label className={labelClass}>
                Selling price (TZS) *
                <input
                  name="selling_price"
                  type="number"
                  min="0"
                  step="0.01"
                  required
                  className={inputClass}
                />
              </label>
            </div>

            <label className={labelClass}>
              Description
              <textarea name="description" rows={2} className={inputClass} />
            </label>

            <label className={labelClass}>
              Product image (optional, JPEG/PNG/WebP max 5 MB)
              <input
                name="image"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="font-body text-body-sm text-light-on-surface file:mr-sm file:rounded-sm file:border-0 file:bg-light-surface-muted file:px-md file:py-xs file:font-label file:text-label-md file:text-light-on-surface"
              />
            </label>

            <label className="flex items-center gap-sm font-body text-body-md text-light-on-surface">
              <input name="generate_barcode" type="checkbox" defaultChecked className="accent-primary" />
              Generate internal Code 128 barcode automatically
            </label>

            {state.status === "error" ? (
              <p role="alert" className="rounded-sm bg-error-container px-md py-sm font-body text-body-sm text-on-error-container">
                {state.message}
              </p>
            ) : null}

            <div className="flex justify-end gap-md">
              <button
                type="button"
                onClick={close}
                className="inline-flex items-center rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={pending}
                className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90 disabled:opacity-60"
              >
                {pending ? "Saving…" : "Save product"}
              </button>
            </div>
          </form>
        )}
      </dialog>
    </>
  );
}
