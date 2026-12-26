"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { API_BASE, ApiError, apiFetch, getAccessToken } from "@/lib/api";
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

    const imageFile = formData.get("image");
    if (imageFile instanceof File && imageFile.size > 0) {
      const uploadBody = new FormData();
      uploadBody.append("file", imageFile);
      const token = await getAccessToken();
      const uploadRes = await fetch(`${API_BASE}/products/${product.id}/image`, {
        method: "POST",
        headers: token ? { authorization: `Bearer ${token}` } : {},
        body: uploadBody,
        cache: "no-store",
      });
      if (!uploadRes.ok) {
        let errorMessage = "Product created, but image upload failed.";
        try {
          const payload = (await uploadRes.json()) as { error?: { message?: string } };
          errorMessage = payload.error?.message ?? errorMessage;
        } catch {
          // Keep default message.
        }
        revalidatePath("/products");
        return { status: "error", message: errorMessage };
      }
    }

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

export type ProductImageState =
  | { status: "idle" }
  | { status: "error"; message: string }
  | { status: "success"; message: string; imageUrl: string | null };

/** Uploads or replaces a product image via Cloudinary. */
export async function uploadProductImageAction(
  _previous: ProductImageState,
  formData: FormData,
): Promise<ProductImageState> {
  const productId = String(formData.get("product_id") ?? "").trim();
  const file = formData.get("file");
  if (!productId) return { status: "error", message: "Missing product ID." };
  if (!(file instanceof File) || file.size === 0) {
    return { status: "error", message: "Please select an image file first." };
  }

  try {
    const token = await getAccessToken();
    const uploadBody = new FormData();
    uploadBody.append("file", file);
    const response = await fetch(`${API_BASE}/products/${productId}/image`, {
      method: "POST",
      headers: token ? { authorization: `Bearer ${token}` } : {},
      body: uploadBody,
      cache: "no-store",
    });

    if (!response.ok) {
      let msg = "Failed to upload product image.";
      try {
        const payload = (await response.json()) as { error?: { message?: string } };
        msg = payload.error?.message ?? msg;
      } catch {
        // Keep fallback.
      }
      return { status: "error", message: msg };
    }

    const updated = (await response.json()) as ProductDetail;
    revalidatePath("/products");
    revalidatePath(`/products/${productId}`);
    return {
      status: "success",
      message: "Product image updated.",
      imageUrl: updated.image_url,
    };
  } catch (error) {
    return { status: "error", message: message(error) };
  }
}

/** Removes a product image from Cloudinary and clears it in PostgreSQL. */
export async function deleteProductImageAction(
  _previous: ProductImageState,
  formData: FormData,
): Promise<ProductImageState> {
  const productId = String(formData.get("product_id") ?? "").trim();
  if (!productId) return { status: "error", message: "Missing product ID." };

  try {
    await apiFetch<ProductDetail>(`/products/${productId}/image`, {
      method: "DELETE",
    });
    revalidatePath("/products");
    revalidatePath(`/products/${productId}`);
    return {
      status: "success",
      message: "Product image removed.",
      imageUrl: null,
    };
  } catch (error) {
    return { status: "error", message: message(error) };
  }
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

export type UpdateProductState =
  | { status: "idle" }
  | { status: "error"; message: string }
  | { status: "updated"; message: string };

/** Updates a product's details/pricing (owner or manage_products_prices). */
export async function updateProductAction(
  _previous: UpdateProductState,
  formData: FormData,
): Promise<UpdateProductState> {
  const productId = String(formData.get("product_id") ?? "").trim();
  const name = String(formData.get("name") ?? "").trim();
  const categoryId = String(formData.get("category_id") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  const sellingPrice = String(formData.get("selling_price") ?? "").trim();
  const originalSellingPrice = String(formData.get("original_selling_price") ?? "").trim();
  const costPrice = String(formData.get("cost_price") ?? "").trim();
  const originalCostPrice = String(formData.get("original_cost_price") ?? "").trim();
  const isActive = formData.get("is_active") === "on";
  const password = String(formData.get("password") ?? "");

  if (!productId) return { status: "error", message: "Missing product ID." };
  if (!name) return { status: "error", message: "Product name is required." };
  if (!sellingPrice || Number(sellingPrice) < 0) {
    return { status: "error", message: "Enter a valid selling price." };
  }

  const sellingChanged =
    Number(sellingPrice).toFixed(2) !== Number(originalSellingPrice || "0").toFixed(2);
  const costChanged =
    costPrice !== "" &&
    Number(costPrice).toFixed(2) !== Number(originalCostPrice || "0").toFixed(2);
  const priceChanged = sellingChanged || costChanged;

  if (priceChanged && !password) {
    return {
      status: "error",
      message: "Enter your password to authorize price changes.",
    };
  }

  try {
    const headers: Record<string, string> = {};
    if (priceChanged) {
      const reauth = await apiFetch<{ reauth_token: string }>("/auth/reauthenticate", {
        method: "POST",
        body: { password },
      });
      headers["X-Reauth-Token"] = reauth.reauth_token;
    }

    const body: Record<string, unknown> = {
      name,
      description: description || null,
      is_active: isActive,
      reason: "Updated from web dashboard",
    };
    if (categoryId) body.category_id = categoryId;
    if (sellingChanged) body.base_selling_price = Number(sellingPrice).toFixed(2);
    if (costChanged) body.cost_price = Number(costPrice).toFixed(2);

    await apiFetch<ProductDetail>(`/products/${productId}`, {
      method: "PATCH",
      headers,
      body,
    });
    revalidatePath("/products");
    revalidatePath(`/products/${productId}`);
    return { status: "updated", message: "Product updated successfully." };
  } catch (error) {
    return { status: "error", message: message(error) };
  }
}

export type DeleteProductState =
  | { status: "idle" }
  | { status: "error"; message: string };

/** Permanently deletes a product (owner only). Redirects to /products on success. */
export async function deleteProductAction(
  _previous: DeleteProductState,
  formData: FormData,
): Promise<DeleteProductState> {
  const productId = String(formData.get("product_id") ?? "").trim();
  if (!productId) return { status: "error", message: "Missing product ID." };

  try {
    await apiFetch<{ message: string }>(`/products/${productId}`, {
      method: "DELETE",
    });
  } catch (error) {
    return { status: "error", message: message(error) };
  }

  revalidatePath("/products");
  redirect("/products");
}

export type CategoryActionState =
  | { status: "idle" }
  | { status: "error"; message: string }
  | { status: "success"; message: string };

/** Creates a new product category. */
export async function createCategoryAction(
  _previous: CategoryActionState,
  formData: FormData,
): Promise<CategoryActionState> {
  const name = String(formData.get("name") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  if (!name) return { status: "error", message: "Category name is required." };

  try {
    await apiFetch<Category>("/categories", {
      method: "POST",
      body: {
        name,
        ...(description ? { description } : {}),
        reason: "Created from web dashboard",
      },
    });
    revalidatePath("/products");
    return { status: "success", message: `Category "${name}" created.` };
  } catch (error) {
    return { status: "error", message: message(error) };
  }
}

/** Updates an existing product category's name, description, or active state. */
export async function updateCategoryAction(
  _previous: CategoryActionState,
  formData: FormData,
): Promise<CategoryActionState> {
  const categoryId = String(formData.get("category_id") ?? "").trim();
  const name = String(formData.get("name") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  const isActive = formData.get("is_active") === "on";
  if (!categoryId) return { status: "error", message: "Missing category ID." };
  if (!name) return { status: "error", message: "Category name is required." };

  try {
    await apiFetch<Category>(`/categories/${categoryId}`, {
      method: "PATCH",
      body: {
        name,
        description: description || null,
        is_active: isActive,
        reason: "Updated from web dashboard",
      },
    });
    revalidatePath("/products");
    return { status: "success", message: `Category "${name}" updated.` };
  } catch (error) {
    return { status: "error", message: message(error) };
  }
}

/** Permanently deletes an unused category (owner only). */
export async function deleteCategoryAction(
  _previous: CategoryActionState,
  formData: FormData,
): Promise<CategoryActionState> {
  const categoryId = String(formData.get("category_id") ?? "").trim();
  if (!categoryId) return { status: "error", message: "Missing category ID." };

  try {
    await apiFetch<{ message: string }>(`/categories/${categoryId}`, {
      method: "DELETE",
    });
    revalidatePath("/products");
    return { status: "success", message: "Category deleted." };
  } catch (error) {
    return { status: "error", message: message(error) };
  }
}
