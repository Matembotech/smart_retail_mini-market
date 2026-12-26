"use client";

import { useActionState, useRef, useEffect } from "react";

import {
  deleteProductAction,
  updateProductAction,
  type DeleteProductState,
  type UpdateProductState,
} from "@/lib/actions/products";
import type { Category, ProductDetail } from "@/lib/api-types";
import { useToast } from "@/components/toast";

const inputClass =
  "rounded-sm border border-light-outline-variant bg-light-surface-card px-md py-sm font-body text-body-md text-light-on-surface focus:border-primary focus:ring-1 focus:ring-primary w-full";
const labelClass = "flex flex-col gap-xs font-label text-label-md text-light-on-surface";

export function ProductOwnerActions({
  product,
  categories,
}: {
  product: ProductDetail;
  categories: Category[];
}) {
  const editDialogRef = useRef<HTMLDialogElement>(null);
  const deleteDialogRef = useRef<HTMLDialogElement>(null);
  const { toast } = useToast();

  const [updateState, updateAction, updating] = useActionState(
    updateProductAction,
    { status: "idle" } as UpdateProductState,
  );
  const [deleteState, deleteAction, deleting] = useActionState(
    deleteProductAction,
    { status: "idle" } as DeleteProductState,
  );

  useEffect(() => {
    const state = updateState as { status: string; message?: string };
    if (state.status === "updated") {
      toast((state.message as string) ?? "", "success");
    } else if (state.status === "error") {
      toast((state.message as string) ?? "", "error");
    }
  }, [updateState, toast]);

  useEffect(() => {
    const state = deleteState as { status: string; message?: string };
    if (state.status === "success") {
      toast((state.message as string) ?? "", "success");
    } else if (state.status === "error") {
      toast((state.message as string) ?? "", "error");
    }
  }, [deleteState, toast]);

  return (
    <div className="flex flex-wrap items-center gap-sm">
      <button
        type="button"
        onClick={() => editDialogRef.current?.showModal()}
        className="inline-flex items-center gap-xs rounded-sm border border-light-outline-variant px-md py-xs font-label text-label-md text-light-on-surface hover:bg-light-surface-muted"
      >
        <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
          edit
        </span>
        Edit product
      </button>

      <button
        type="button"
        onClick={() => deleteDialogRef.current?.showModal()}
        className="inline-flex items-center gap-xs rounded-sm border border-error px-md py-xs font-label text-label-md text-error hover:bg-error-container"
      >
        <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
          delete
        </span>
        Delete product
      </button>

      {/* Edit product modal */}
      <dialog
        ref={editDialogRef}
        aria-label="Edit product"
        className="w-full max-w-[512px] rounded-lg border border-light-outline-variant bg-light-surface-card p-0 shadow-xl backdrop:bg-black/40"
      >
        <div className="flex items-center justify-between border-b border-light-outline-variant px-xl py-lg">
          <h2 className="font-headline text-headline-sm text-light-on-surface">
            Edit product
          </h2>
          <button
            type="button"
            onClick={() => editDialogRef.current?.close()}
            aria-label="Close"
            className="w-8 h-8 rounded-sm inline-flex items-center justify-center text-light-on-surface-muted hover:bg-light-surface-muted"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>

        <form action={updateAction} className="flex flex-col gap-md p-xl">
          <input type="hidden" name="product_id" value={product.id} />
          <input
            type="hidden"
            name="original_selling_price"
            value={product.base_selling_price}
          />
          <input
            type="hidden"
            name="original_cost_price"
            value={product.cost_price}
          />

          <label className={labelClass}>
            Product name *
            <input name="name" defaultValue={product.name} required className={inputClass} />
          </label>

          <label className={labelClass}>
            Category
            <select
              name="category_id"
              defaultValue={product.category_id}
              className={inputClass}
            >
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                </option>
              ))}
            </select>
          </label>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-md">
            <label className={labelClass}>
              Cost price (TZS)
              <input
                name="cost_price"
                type="number"
                min="0"
                step="0.01"
                defaultValue={product.cost_price}
                className={inputClass}
              />
            </label>
            <label className={labelClass}>
              Selling price (TZS) *
              <input
                name="selling_price"
                type="number"
                min="0"
                step="0.01"
                defaultValue={product.base_selling_price}
                required
                className={inputClass}
              />
            </label>
          </div>

          <label className={labelClass}>
            Description
            <textarea
              name="description"
              rows={2}
              defaultValue={product.description ?? ""}
              className={inputClass}
            />
          </label>

          <label className="flex items-center gap-sm font-body text-body-md text-light-on-surface">
            <input
              name="is_active"
              type="checkbox"
              defaultChecked={product.is_active}
              className="accent-primary"
            />
            Active (visible in POS)
          </label>

          <label className={labelClass}>
            Your password (required only when changing prices)
            <input name="password" type="password" className={inputClass} />
          </label>

          <div className="flex justify-end gap-md pt-xs">
            <button
              type="button"
              onClick={() => editDialogRef.current?.close()}
              className="inline-flex items-center rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-md text-light-on-surface hover:bg-light-surface-muted"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={updating}
              className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-md text-on-primary hover:bg-primary/90 disabled:opacity-60"
            >
              {updating ? "Saving…" : "Save changes"}
            </button>
          </div>
        </form>
      </dialog>

      {/* Delete confirmation modal */}
      <dialog
        ref={deleteDialogRef}
        aria-label="Delete product"
        className="w-full max-w-[420px] rounded-lg border border-light-outline-variant bg-light-surface-card p-0 shadow-xl backdrop:bg-black/40"
      >
        <form action={deleteAction} className="flex flex-col gap-lg p-xl">
          <input type="hidden" name="product_id" value={product.id} />
          <div>
            <h2 className="font-headline text-headline-sm text-light-on-surface">
              Delete &ldquo;{product.name}&rdquo;?
            </h2>
            <p className="mt-xs font-body text-body-sm text-light-on-surface-muted">
              This permanently removes the product and its Cloudinary image. Products with sales or inventory history cannot be deleted — deactivate them instead.
            </p>
          </div>

          <div className="flex justify-end gap-md">
            <button
              type="button"
              onClick={() => deleteDialogRef.current?.close()}
              className="inline-flex items-center rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-md text-light-on-surface hover:bg-light-surface-muted"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={deleting}
              className="inline-flex items-center rounded-sm bg-error px-lg py-sm font-label text-label-md text-on-error hover:bg-error/90 disabled:opacity-60"
            >
              {deleting ? "Deleting…" : "Delete permanently"}
            </button>
          </div>
        </form>
      </dialog>
    </div>
  );
}
