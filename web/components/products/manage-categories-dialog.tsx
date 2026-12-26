"use client";

import { useActionState, useRef, useState } from "react";

import {
  createCategoryAction,
  deleteCategoryAction,
  updateCategoryAction,
  type CategoryActionState,
} from "@/lib/actions/products";
import type { Category } from "@/lib/api-types";

const initialState: CategoryActionState = { status: "idle" };

const inputClass =
  "rounded-sm border border-light-outline-variant bg-light-surface-card px-md py-xs font-body text-body-sm text-light-on-surface focus:border-primary focus:ring-1 focus:ring-primary w-full";

export function ManageCategoriesDialog({
  categories,
}: {
  categories: Category[];
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [editingId, setEditingId] = useState<string | null>(null);

  const [createState, createAction, creating] = useActionState(
    createCategoryAction,
    initialState,
  );
  const [updateState, updateAction, updating] = useActionState(
    updateCategoryAction,
    initialState,
  );
  const [deleteState, deleteAction, deleting] = useActionState(
    deleteCategoryAction,
    initialState,
  );

  const feedback =
    deleteState.status !== "idle"
      ? deleteState
      : updateState.status !== "idle"
        ? updateState
        : createState.status !== "idle"
          ? createState
          : null;

  return (
    <>
      <button
        type="button"
        onClick={() => dialogRef.current?.showModal()}
        className="inline-flex items-center gap-xs rounded-sm border border-light-outline-variant bg-light-surface-card px-md py-sm font-label text-label-md text-light-on-surface hover:bg-light-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary"
      >
        <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
          category
        </span>
        Categories
      </button>

      <dialog
        ref={dialogRef}
        aria-label="Manage categories"
        className="w-full max-w-[580px] rounded-lg border border-light-outline-variant bg-light-surface-card p-0 shadow-xl backdrop:bg-black/40"
      >
        <div className="flex items-center justify-between border-b border-light-outline-variant px-xl py-lg">
          <div>
            <h2 className="font-headline text-headline-sm text-light-on-surface">
              Manage categories
            </h2>
            <p className="font-body text-body-sm text-light-on-surface-muted">
              Add, edit, or delete product categories.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setEditingId(null);
              dialogRef.current?.close();
            }}
            aria-label="Close"
            className="w-8 h-8 rounded-sm inline-flex items-center justify-center text-light-on-surface-muted hover:bg-light-surface-muted"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>

        <div className="flex flex-col gap-lg p-xl max-h-[75vh] overflow-y-auto">
          {feedback ? (
            <p
              role={feedback.status === "error" ? "alert" : "status"}
              className={`rounded-sm px-md py-xs font-body text-body-sm ${
                feedback.status === "error"
                  ? "bg-error-container text-on-error-container"
                  : "bg-success-container text-on-success-container"
              }`}
            >
              {feedback.message}
            </p>
          ) : null}

          {/* Add category form */}
          <form
            action={createAction}
            className="rounded-md border border-light-outline-variant bg-light-surface p-md flex flex-col gap-sm"
          >
            <p className="font-label text-label-md text-light-on-surface">
              Add new category
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-sm">
              <input
                name="name"
                required
                placeholder="Category name *"
                className={inputClass}
              />
              <input
                name="description"
                placeholder="Description (optional)"
                className={inputClass}
              />
            </div>
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={creating}
                className="inline-flex items-center gap-xs rounded-sm bg-primary px-md py-xs font-label text-label-md text-on-primary hover:bg-primary/90 disabled:opacity-60"
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  add
                </span>
                {creating ? "Adding…" : "Add category"}
              </button>
            </div>
          </form>

          {/* Existing categories list */}
          <div className="flex flex-col gap-sm">
            <p className="font-label text-label-md text-light-on-surface-muted">
              Available categories ({categories.length})
            </p>
            {categories.length === 0 ? (
              <p className="font-body text-body-sm text-light-on-surface-muted py-md text-center">
                No categories yet. Add one above.
              </p>
            ) : (
              categories.map((category) => {
                const isEditing = editingId === category.id;
                return (
                  <div
                    key={category.id}
                    className="rounded-md border border-light-outline-variant p-md flex flex-col gap-sm"
                  >
                    {isEditing ? (
                      <form
                        action={async (formData) => {
                          await updateAction(formData);
                          setEditingId(null);
                        }}
                        className="flex flex-col gap-sm"
                      >
                        <input type="hidden" name="category_id" value={category.id} />
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-sm">
                          <input
                            name="name"
                            required
                            defaultValue={category.name}
                            className={inputClass}
                          />
                          <input
                            name="description"
                            defaultValue={category.description ?? ""}
                            placeholder="Description"
                            className={inputClass}
                          />
                        </div>
                        <div className="flex flex-wrap items-center justify-between gap-sm">
                          <label className="flex items-center gap-xs font-body text-body-sm text-light-on-surface">
                            <input
                              name="is_active"
                              type="checkbox"
                              defaultChecked={category.is_active}
                              className="accent-primary"
                            />
                            Active
                          </label>
                          <div className="flex items-center gap-sm">
                            <button
                              type="button"
                              onClick={() => setEditingId(null)}
                              className="rounded-sm border border-light-outline-variant px-md py-xs font-label text-label-sm text-light-on-surface hover:bg-light-surface-muted"
                            >
                              Cancel
                            </button>
                            <button
                              type="submit"
                              disabled={updating}
                              className="rounded-sm bg-primary px-md py-xs font-label text-label-sm text-on-primary hover:bg-primary/90 disabled:opacity-60"
                            >
                              {updating ? "Saving…" : "Save"}
                            </button>
                          </div>
                        </div>
                      </form>
                    ) : (
                      <div className="flex items-center justify-between gap-md">
                        <div className="min-w-0">
                          <div className="flex items-center gap-sm">
                            <p className="font-body text-body-md font-medium text-light-on-surface truncate">
                              {category.name}
                            </p>
                            <span
                              className={`px-sm py-0.5 rounded-full font-label text-label-sm ${
                                category.is_active
                                  ? "bg-success-container text-on-success-container"
                                  : "bg-neutral-container text-on-neutral-container"
                              }`}
                            >
                              {category.is_active ? "Active" : "Inactive"}
                            </span>
                          </div>
                          {category.description ? (
                            <p className="font-body text-body-sm text-light-on-surface-muted truncate">
                              {category.description}
                            </p>
                          ) : null}
                        </div>
                        <div className="flex items-center gap-xs shrink-0">
                          <button
                            type="button"
                            onClick={() => setEditingId(category.id)}
                            className="inline-flex items-center gap-xs rounded-sm border border-light-outline-variant px-sm py-xs font-label text-label-sm text-light-on-surface hover:bg-light-surface-muted"
                          >
                            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                              edit
                            </span>
                            Edit
                          </button>
                          <form action={deleteAction}>
                            <input type="hidden" name="category_id" value={category.id} />
                            <button
                              type="submit"
                              disabled={deleting}
                              onClick={(event) => {
                                if (
                                  !window.confirm(
                                    `Delete category "${category.name}"? Categories with products cannot be deleted.`,
                                  )
                                ) {
                                  event.preventDefault();
                                }
                              }}
                              className="inline-flex items-center gap-xs rounded-sm border border-error px-sm py-xs font-label text-label-sm text-error hover:bg-error-container disabled:opacity-60"
                            >
                              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                delete
                              </span>
                              Delete
                            </button>
                          </form>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      </dialog>
    </>
  );
}
