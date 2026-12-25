import Link from "next/link";

import { AddProductDialog } from "@/components/products/add-product-dialog";
import { apiFetch } from "@/lib/api";
import type { Category, Product, Unit } from "@/lib/api-types";
import { formatMoney } from "@/lib/format";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Products · Smart Retail Management" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

function first(value: string | string[] | undefined): string {
  return Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
}

export default async function ProductsPage({
  searchParams,
}: {
  searchParams: SearchParams;
}) {
  const params = await searchParams;
  const search = first(params.q).trim();
  const categoryId = first(params.category);

  const query = new URLSearchParams({ limit: "200", is_active: "true" });
  if (search) query.set("search", search);
  if (categoryId) query.set("category_id", categoryId);

  const [products, categories, units] = await Promise.all([
    apiFetch<Product[]>(`/products?${query.toString()}`),
    apiFetch<Category[]>("/categories").catch(() => [] as Category[]),
    apiFetch<Unit[]>("/units").catch(() => [] as Unit[]),
  ]);

  const filterHref = (id: string) => {
    const next = new URLSearchParams();
    if (search) next.set("q", search);
    if (id) next.set("category", id);
    return `/products${next.size ? `?${next.toString()}` : ""}`;
  };

  return (
    <>
      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-lg shadow-sm flex flex-wrap items-center gap-md justify-between">
        <form method="get" className="flex items-center gap-sm flex-1 min-w-64">
          <input
            type="search"
            name="q"
            defaultValue={search}
            placeholder="Search by name or barcode…"
            aria-label="Search products"
            className="w-full max-w-[320px] rounded-sm border border-light-outline-variant bg-light-surface px-md py-xs font-body text-body-sm text-light-on-surface placeholder:text-light-on-surface-muted focus:border-primary focus:ring-1 focus:ring-primary"
          />
          {categoryId ? (
            <input type="hidden" name="category" value={categoryId} />
          ) : null}
        </form>
        <div className="flex items-center gap-sm">
          <Link
            href={filterHref("")}
            className={`px-md py-xs rounded-full font-label text-label-md border ${
              categoryId
                ? "border-light-outline-variant text-light-on-surface-muted hover:bg-light-surface-muted"
                : "bg-primary text-on-primary border-primary"
            }`}
          >
            All ({products.length})
          </Link>
          {categories
            .filter((category) => category.is_active)
            .slice(0, 5)
            .map((category) => (
              <Link
                key={category.id}
                href={filterHref(category.id)}
                className={`px-md py-xs rounded-full font-label text-label-md border ${
                  categoryId === category.id
                    ? "bg-primary text-on-primary border-primary"
                    : "border-light-outline-variant text-light-on-surface-muted hover:bg-light-surface-muted"
                }`}
              >
                {category.name}
              </Link>
            ))}
        </div>
        <AddProductDialog categories={categories} units={units} />
      </section>

      {products.length === 0 ? (
        <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col items-center gap-sm text-center">
          <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
            inventory_2
          </span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">
            No products yet
          </h2>
          <p className="font-body text-body-md text-light-on-surface-muted">
            Add your first product with the button above — a barcode is generated for it automatically.
          </p>
        </section>
      ) : (
        <section
          aria-label="Product list"
          className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-lg"
        >
          {products.map((product) => (
            <article
              key={product.id}
              className="bg-light-surface-card border border-light-outline-variant rounded-lg p-lg shadow-sm flex flex-col gap-md"
            >
              <div className="flex items-start justify-between gap-sm">
                <div className="min-w-0">
                  <h2 className="font-headline text-title-md text-light-on-surface truncate">
                    {product.name}
                  </h2>
                  <p className="font-body text-body-sm text-light-on-surface-muted">
                    {product.category?.name ?? "Uncategorised"} · {product.base_unit?.symbol ?? "unit"}
                  </p>
                </div>
                <span
                  className={`shrink-0 px-sm py-xs rounded-full font-label text-label-sm ${
                    product.is_active
                      ? "bg-success-container text-on-success-container"
                      : "bg-neutral-container text-on-neutral-container"
                  }`}
                >
                  {product.is_active ? "Active" : "Inactive"}
                </span>
              </div>

              {product.description ? (
                <p className="font-body text-body-sm text-light-on-surface-muted line-clamp-2">
                  {product.description}
                </p>
              ) : null}

              <div className="mt-auto flex items-center justify-between border-t border-light-outline-variant pt-md">
                <p className="font-mono text-mono-md text-light-on-surface">
                  {formatMoney(product.base_selling_price)}
                </p>
                <Link
                  href={`/products/${product.id}`}
                  className="font-label text-label-md text-primary hover:underline"
                >
                  Barcode & details
                </Link>
              </div>
            </article>
          ))}
        </section>
      )}
    </>
  );
}
