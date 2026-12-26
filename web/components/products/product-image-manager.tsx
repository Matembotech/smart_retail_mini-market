"use client";

import { useActionState, useState } from "react";

import {
  deleteProductImageAction,
  uploadProductImageAction,
  type ProductImageState,
} from "@/lib/actions/products";

const initialState: ProductImageState = { status: "idle" };

export function ProductImageManager({
  productId,
  productName,
  initialImageUrl,
}: {
  productId: string;
  productName: string;
  initialImageUrl: string | null;
}) {
  const [uploadState, uploadAction, uploading] = useActionState(
    uploadProductImageAction,
    initialState,
  );
  const [deleteState, deleteAction, deleting] = useActionState(
    deleteProductImageAction,
    initialState,
  );
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const activeImageUrl =
    previewUrl ??
    (deleteState.status === "success"
      ? null
      : uploadState.status === "success"
        ? uploadState.imageUrl
        : initialImageUrl);

  const statusMessage =
    uploadState.status === "error"
      ? { type: "error" as const, text: uploadState.message }
      : deleteState.status === "error"
        ? { type: "error" as const, text: deleteState.message }
        : uploadState.status === "success"
          ? { type: "success" as const, text: uploadState.message }
          : deleteState.status === "success"
            ? { type: "success" as const, text: deleteState.message }
            : null;

  return (
    <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
      <div className="flex flex-wrap items-start gap-lg">
        <div className="w-32 h-32 rounded-md border border-light-outline-variant bg-light-surface overflow-hidden flex items-center justify-center shrink-0">
          {activeImageUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={activeImageUrl}
              alt={productName}
              className="w-full h-full object-cover"
            />
          ) : (
            <span
              className="material-symbols-outlined text-[40px] text-light-on-surface-muted"
              aria-hidden="true"
            >
              image
            </span>
          )}
        </div>

        <div className="flex-1 min-w-64 flex flex-col gap-md">
          <div>
            <h2 className="font-headline text-headline-sm text-light-on-surface">
              Product image
            </h2>
            <p className="font-body text-body-sm text-light-on-surface-muted">
              Stored securely in Cloudinary and automatically displayed on the Flutter POS app and cart. JPEG, PNG or WebP (max 5 MB).
            </p>
          </div>

          <form action={uploadAction} className="flex flex-wrap items-center gap-sm">
            <input type="hidden" name="product_id" value={productId} />
            <input
              type="file"
              name="file"
              accept="image/jpeg,image/png,image/webp"
              required
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) {
                  setPreviewUrl(URL.createObjectURL(file));
                } else {
                  setPreviewUrl(null);
                }
              }}
              className="font-body text-body-sm text-light-on-surface file:mr-sm file:rounded-sm file:border-0 file:bg-light-surface-muted file:px-md file:py-xs file:font-label file:text-label-md file:text-light-on-surface"
            />
            <button
              type="submit"
              disabled={uploading || deleting}
              className="inline-flex items-center gap-xs rounded-sm bg-primary px-lg py-xs font-label text-label-md text-on-primary hover:bg-primary/90 disabled:opacity-60"
            >
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                cloud_upload
              </span>
              {uploading ? "Uploading…" : activeImageUrl ? "Replace image" : "Upload image"}
            </button>
          </form>

          {activeImageUrl ? (
            <form action={deleteAction}>
              <input type="hidden" name="product_id" value={productId} />
              <button
                type="submit"
                disabled={uploading || deleting}
                onClick={() => setPreviewUrl(null)}
                className="inline-flex items-center gap-xs rounded-sm border border-error px-md py-xs font-label text-label-md text-error hover:bg-error-container disabled:opacity-60"
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  delete
                </span>
                {deleting ? "Removing…" : "Remove image"}
              </button>
            </form>
          ) : null}

          {statusMessage ? (
            <p
              role={statusMessage.type === "error" ? "alert" : "status"}
              className={`rounded-sm px-md py-xs font-body text-body-sm ${
                statusMessage.type === "error"
                  ? "bg-error-container text-on-error-container"
                  : "bg-success-container text-on-success-container"
              }`}
            >
              {statusMessage.text}
            </p>
          ) : null}
        </div>
      </div>
    </section>
  );
}
