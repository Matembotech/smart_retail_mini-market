import Link from "next/link";
import { notFound } from "next/navigation";

import { BarcodeSvg } from "@/components/barcode-svg";
import { ProductImageManager } from "@/components/products/product-image-manager";
import { ProductOwnerActions } from "@/components/products/product-owner-actions";
import { ApiError, apiFetch } from "@/lib/api";
import type { Category, ProductDetail } from "@/lib/api-types";
import {
  assignBarcodeAction,
  generateBarcodeAction,
} from "@/lib/actions/products";
import { formatDate, formatMoney } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Product · Smart Retail Management" };

export default async function ProductDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  let product: ProductDetail;
  let categories: Category[] = [];
  try {
    [product, categories] = await Promise.all([
      apiFetch<ProductDetail>(`/products/${id}`),
      apiFetch<Category[]>("/categories").catch(() => [] as Category[]),
    ]);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  }

  const activeBarcodes = product.barcodes.filter((barcode) => barcode.is_active);

  return (
    <>
      <div className="flex items-center gap-sm">
        <Link
          href="/products"
          className="inline-flex items-center gap-xs font-label text-label-md text-light-on-surface-muted hover:text-light-on-surface"
        >
          <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
            arrow_back
          </span>
          Products
        </Link>
      </div>

      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
        <div className="flex flex-wrap items-start justify-between gap-md">
          <div>
            <h1 className="font-headline text-headline-md text-light-on-surface">
              {product.name}
            </h1>
            <p className="font-body text-body-sm text-light-on-surface-muted">
              {product.category?.name ?? "Uncategorised"} · base unit{" "}
              {product.base_unit?.name ?? "—"} · added {formatDate(product.created_at)}
            </p>
          </div>
          <div className="text-right">
            <p className="font-mono text-mono-lg text-light-on-surface">
              {formatMoney(product.base_selling_price)}
            </p>
            <p className="font-body text-body-sm text-light-on-surface-muted">
              cost {formatMoney(product.cost_price)}
            </p>
          </div>
        </div>
        {product.description ? (
          <p className="font-body text-body-md text-light-on-surface-muted">
            {product.description}
          </p>
        ) : null}
        <div className="border-t border-light-outline-variant pt-md">
          <ProductOwnerActions product={product} categories={categories} />
        </div>
      </section>

      <ProductImageManager
        productId={product.id}
        productName={product.name}
        initialImageUrl={product.image_url}
      />

      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg">
        <div className="flex flex-wrap items-center justify-between gap-md">
          <h2 className="font-headline text-headline-sm text-light-on-surface">
            Barcodes
          </h2>
          <div className="flex flex-wrap items-center gap-md">
            <form action={generateBarcodeAction}>
              <input type="hidden" name="product_id" value={product.id} />
              <button
                type="submit"
                className="inline-flex items-center gap-xs rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90"
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  qr_code_2
                </span>
                Generate internal barcode
              </button>
            </form>
            <form action={assignBarcodeAction} className="flex items-center gap-sm">
              <input type="hidden" name="product_id" value={product.id} />
              <input
                name="barcode_value"
                placeholder="Manufacturer barcode (EAN/UPC)"
                aria-label="Manufacturer barcode"
                className="rounded-sm border border-light-outline-variant bg-light-surface px-md py-xs font-mono text-mono-sm text-light-on-surface focus:border-primary focus:ring-1 focus:ring-primary"
              />
              <button
                type="submit"
                className="inline-flex items-center rounded-sm border border-light-outline-variant px-md py-xs font-label text-label-md text-light-on-surface hover:bg-light-surface-muted"
              >
                Assign
              </button>
            </form>
          </div>
        </div>

        {activeBarcodes.length === 0 ? (
          <p className="font-body text-body-md text-light-on-surface-muted">
            No barcode yet. Generate an internal Code 128 barcode, or assign the
            manufacturer barcode printed on the pack.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-lg">
            {activeBarcodes.map((barcode) => (
              <div
                key={barcode.id}
                className="flex flex-col items-center gap-sm rounded-md border border-light-outline-variant p-lg"
              >
                <BarcodeSvg value={barcode.barcode_value} />
                <p className="font-body text-body-sm text-light-on-surface-muted">
                  {barcode.barcode_type.replace(/_/g, " ")} ·{" "}
                  {barcode.unit?.name ?? "base unit"}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-md">
        <h2 className="font-headline text-headline-sm text-light-on-surface">
          Selling units
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left font-body text-body-md">
            <thead>
              <tr className="border-b border-light-outline-variant text-light-on-surface-muted font-label text-label-md">
                <th className="py-sm pr-md">Unit</th>
                <th className="py-sm pr-md">Factor to base</th>
                <th className="py-sm pr-md">Pack price</th>
                <th className="py-sm">Default</th>
              </tr>
            </thead>
            <tbody>
              {product.unit_conversions.map((conversion) => (
                <tr key={conversion.id} className="border-b border-light-outline-variant last:border-0">
                  <td className="py-sm pr-md">{conversion.unit?.name ?? "—"}</td>
                  <td className="py-sm pr-md font-mono text-mono-sm">{conversion.factor_to_base}</td>
                  <td className="py-sm pr-md">{conversion.selling_price ? formatMoney(conversion.selling_price) : "—"}</td>
                  <td className="py-sm">
                    {conversion.is_default_sale_unit ? (
                      <span className="px-sm py-xs rounded-full bg-success-container text-on-success-container font-label text-label-sm">
                        Default
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
