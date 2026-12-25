"use server";

import { revalidatePath } from "next/cache";

import { ApiError, apiFetch } from "@/lib/api";
import type { Barcode, Category, ProductDetail, Unit } from "@/lib/api-types";

export type AddProductState =
  | { status: "idle" }
  | { status: "error"; message: string }
  | {
      status: "created";
      productId: string;
      productName: string;
      barcode: string | null;
    };

function message(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Unexpected error. Please try again.";
}

async function resolveCategoryId(formData: FormData): Promise<string> {
  const existing = String(formData.get("category_id") ?? "");
  if (existing) return existing;
  const name = String(formData.get("new_category") ?? "").trim();
  if (!name) throw new ApiError(422, "VALIDATION", "Choose a category or type a new one.");
  const category = await apiFetch<Category>("/categories", {
    method: "POST",
    body: { name, reason: "Created from web dashboard" },
  });
  return category.id;
}

async function resolveUnitId(formData: FormData): Promise<string> {
  const existing = String(formData.get("unit_id") ?? "");
  if (existing) return existing;
  const name = String(formData.get("new_unit") ?? "").trim();
  if (!name) throw new ApiError(422, "VALIDATION", "Choose a unit or type a new one.");
  const unit = await apiFetch<Unit>("/units", {
    method: "POST",
    body: {
      name,
      symbol: name.slice(0, 8),
      unit_kind: String(formData.get("new_unit_kind") ?? "piece"),
      reason: "Created from web dashboard",
    },
  });
  return unit.id;
}

/** Creates a product (plus inline category/unit if needed) and its barcode. */
export async function createProductAction(
  _previous: AddProductState,
  formData: FormData,
): Promise<AddProductState> {
  const name = String(formData.get("name") ?? "").trim();
  const sellingPrice = String(formData.get("selling_price") ?? "").trim();
  const costPrice = String(formData.get("cost_price") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  const generateBarcode = formData.get("generate_barcode") === "on";

  if (!name) return { status: "error", message: "Product name is required." };
  if (!sellingPrice || Number(sellingPrice) <= 0) {
    return { status: "error", message: "A selling price greater than zero is required." };
  }

  try {
    const [categoryId, unitId] = [
      await resolveCategoryId(formData),
      await resolveUnitId(formData),
    ];

    const product = await apiFetch<ProductDetail>("/products", {
      method: "POST",
      body: {
        name,
        category_id: categoryId,
        base_unit_id: unitId,
        base_selling_price: sellingPrice,
        ...(costPrice ? { cost_price: costPrice } : {}),
        ...(description ? { description } : {}),
        reason: "Created from web dashboard",
      },
    });

    let barcode: string | null = null;
    if (generateBarcode) {
      const created = await apiFetch<Barcode>(
        `/products/${product.id}/barcodes`,
        { method: "POST", body: { barcode_value: null } },
      );
      barcode = created.barcode_value;
    }

    revalidatePath("/products");
    return {
      status: "created",
      productId: product.id,
      productName: product.name,
      barcode,
    };
  } catch (error) {
    return { status: "error", message: message(error) };
  }
}

/** Generates an internal Code 128 barcode for an existing product. */
export async function generateBarcodeAction(formData: FormData): Promise<void> {
  const productId = String(formData.get("product_id") ?? "");
  if (!productId) return;
  await apiFetch<Barcode>(`/products/${productId}/barcodes`, {
    method: "POST",
    body: { barcode_value: null },
  });
  revalidatePath(`/products/${productId}`);
}

/** Assigns an existing manufacturer barcode to a product. */
export async function assignBarcodeAction(formData: FormData): Promise<void> {
  const productId = String(formData.get("product_id") ?? "");
  const barcodeValue = String(formData.get("barcode_value") ?? "").trim();
  if (!productId || !barcodeValue) return;
  await apiFetch<Barcode>(`/products/${productId}/barcodes`, {
    method: "POST",
    body: { barcode_value: barcodeValue },
  });
  revalidatePath(`/products/${productId}`);
}
