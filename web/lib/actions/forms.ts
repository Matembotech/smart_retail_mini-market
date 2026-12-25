"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";

/** Structurally matches FormState in components/action-dialog.tsx. */
type FormState = { status: "idle" | "error" | "done"; message?: string };

const str = (formData: FormData, key: string) => String(formData.get(key) ?? "").trim();

function done(message: string): FormState {
  return { status: "done", message };
}

function fail(error: unknown): FormState {
  if (error instanceof ApiError) return { status: "error", message: error.message };
  return { status: "error", message: "Unexpected error. Please try again." };
}

/** Exchanges the signed-in user's password for a short-lived reauth token. */
async function reauthenticate(password: string): Promise<string> {
  const data = await apiFetch<{ reauth_token: string }>("/auth/reauthenticate", {
    method: "POST",
    body: { password },
  });
  return data.reauth_token;
}

// --------------------------------------------------------------------------- //
// Inventory
// --------------------------------------------------------------------------- //
export async function adjustStockAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const productId = str(formData, "product_id");
  const delta = str(formData, "quantity_delta");
  const reorderLevel = str(formData, "reorder_level");
  const reason = str(formData, "reason");
  const password = str(formData, "password");

  if (!productId) return { status: "error", message: "Choose a product." };
  if (!delta && !reorderLevel) {
    return { status: "error", message: "Enter a quantity change or a reorder level." };
  }
  if (!reason) return { status: "error", message: "A reason is required." };
  if (!password) return { status: "error", message: "Enter your password to authorise." };

  try {
    const reauthToken = await reauthenticate(password);
    await apiFetch("/inventory/adjust", {
      method: "POST",
      headers: { "X-Reauth-Token": reauthToken },
      body: {
        product_id: productId,
        ...(delta ? { quantity_delta: delta } : {}),
        ...(reorderLevel ? { reorder_level: reorderLevel } : {}),
        reason,
      },
    });
    revalidatePath("/inventory");
    return done("Stock updated and recorded in the audit trail.");
  } catch (error) {
    return fail(error);
  }
}

export async function setReorderLevelAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const productId = str(formData, "product_id");
  const reorderLevel = str(formData, "reorder_level");
  if (!productId || !reorderLevel) {
    return { status: "error", message: "Enter a reorder level." };
  }
  try {
    await apiFetch(`/inventory/${productId}/reorder-level`, {
      method: "PATCH",
      body: { reorder_level: reorderLevel, reason: "Updated from web dashboard" },
    });
    revalidatePath("/inventory");
    return done("Reorder level updated.");
  } catch (error) {
    return fail(error);
  }
}

// --------------------------------------------------------------------------- //
// Suppliers
// --------------------------------------------------------------------------- //
function supplierBody(formData: FormData) {
  const optional = (key: string) => (str(formData, key) ? str(formData, key) : undefined);
  return {
    contact_name: optional("contact_name"),
    phone: optional("phone"),
    email: optional("email"),
    address: optional("address"),
  };
}

export async function createSupplierAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const name = str(formData, "name");
  if (!name) return { status: "error", message: "Supplier name is required." };
  try {
    await apiFetch("/suppliers", { method: "POST", body: { name, ...supplierBody(formData) } });
    revalidatePath("/suppliers");
    return done("Supplier added.");
  } catch (error) {
    return fail(error);
  }
}

export async function updateSupplierAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const supplierId = str(formData, "supplier_id");
  const name = str(formData, "name");
  if (!supplierId || !name) return { status: "error", message: "Supplier name is required." };
  try {
    await apiFetch(`/suppliers/${supplierId}`, {
      method: "PATCH",
      body: { name, ...supplierBody(formData), is_active: formData.get("is_active") === "on" },
    });
    revalidatePath("/suppliers");
    return done("Supplier updated.");
  } catch (error) {
    return fail(error);
  }
}

// --------------------------------------------------------------------------- //
// Employees
// --------------------------------------------------------------------------- //
type CredentialsNotification = {
  channel?: "email" | "in_app" | null;
  status?: string | null;
  recipient_email?: string | null;
  delivery_mode?: string | null;
};

function credentialDeliveryNote(note?: CredentialsNotification | null): string {
  if (!note?.channel) return "";
  if (note.channel === "email") {
    const recipient = note.recipient_email
      ? `to ${note.recipient_email}`
      : "to the employee's email";
    const via =
      note.delivery_mode === "smtp" ? "emailed" : "queued in the local email outbox";
    const status = note.status && note.status !== "sent" ? ` (status: ${note.status})` : "";
    const hint =
      note.delivery_mode === "outbox" ? " Configure SMTP to send external email." : "";
    return ` Login details ${via} ${recipient}${status}.${hint}`;
  }
  return " No email on file: login details were saved as an in-app notification for the employee.";
}

export async function createEmployeeAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const fullName = str(formData, "full_name");
  if (!fullName) return { status: "error", message: "Full name is required." };
  const optional = (key: string) => (str(formData, key) ? str(formData, key) : undefined);
  const permissions = formData.getAll("permission").map(String);
  try {
    const created = await apiFetch<{
      temporary_password?: string | null;
      credentials_notification?: CredentialsNotification | null;
    }>("/employees", {
      method: "POST",
      body: {
        full_name: fullName,
        username: optional("username"),
        email: optional("email"),
        phone: optional("phone"),
        password: optional("password"),
        permissions,
      },
    });
    revalidatePath("/employees");
    revalidatePath("/permissions");
    let message = `Employee created.${credentialDeliveryNote(created.credentials_notification)}`;
    if (created.temporary_password) {
      message += ` Temporary password (shown once): ${created.temporary_password}`;
    }
    return done(message);
  } catch (error) {
    return fail(error);
  }
}

export async function resetEmployeePasswordAction(
  _prev: FormState,
  formData: FormData,
): Promise<FormState> {
  const userId = str(formData, "user_id");
  if (!userId) return { status: "error", message: "Missing employee." };
  try {
    const result = await apiFetch<{
      temporary_password?: string | null;
      credentials_notification?: CredentialsNotification | null;
    }>(`/employees/${userId}/reset-password`, {
      method: "POST",
      body: { reason: str(formData, "reason") || "Password reset from web dashboard" },
    });
    revalidatePath("/employees");
    let message = `Password reset.${credentialDeliveryNote(result.credentials_notification)}`;
    if (result.temporary_password) {
      message += ` Temporary password (shown once): ${result.temporary_password}`;
    }
    return done(message);
  } catch (error) {
    return fail(error);
  }
}

export async function updateEmployeeAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const userId = str(formData, "user_id");
  if (!userId) return { status: "error", message: "Missing employee." };
  const optional = (key: string) => (str(formData, key) ? str(formData, key) : undefined);
  try {
    await apiFetch(`/employees/${userId}`, {
      method: "PATCH",
      body: {
        full_name: optional("full_name"),
        email: optional("email"),
        phone: optional("phone"),
        username: optional("username"),
        is_active: formData.get("is_active") === "on",
        reason: "Updated from web dashboard",
      },
    });
    revalidatePath("/employees");
    return done("Employee updated.");
  } catch (error) {
    return fail(error);
  }
}

export async function deleteEmployeeAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const userId = str(formData, "user_id");
  if (!userId) return { status: "error", message: "Missing employee." };
  if (formData.get("confirm_delete") !== "on") {
    return { status: "error", message: "Confirm that you want to delete this employee account." };
  }
  const reason = str(formData, "reason") || "Deleted from web dashboard";
  try {
    await apiFetch(`/employees/${userId}?reason=${encodeURIComponent(reason)}`, {
      method: "DELETE",
    });
    revalidatePath("/employees");
    revalidatePath("/permissions");
    return done("Employee account deleted.");
  } catch (error) {
    return fail(error);
  }
}

export async function setEmployeePermissionsAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const userId = str(formData, "user_id");
  const permissions = formData.getAll("permission").map(String);
  if (!userId) return { status: "error", message: "Missing employee." };
  try {
    await apiFetch(`/employees/${userId}/permissions`, {
      method: "PUT",
      body: { permissions, reason: "Updated from web dashboard" },
    });
    revalidatePath("/permissions");
    return done("Permissions saved.");
  } catch (error) {
    return fail(error);
  }
}

// --------------------------------------------------------------------------- //
// Expenses
// --------------------------------------------------------------------------- //
export async function createExpenseAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const categoryId = str(formData, "category_id");
  const amount = str(formData, "amount");
  const description = str(formData, "description");
  const spentAt = str(formData, "spent_at");
  if (!categoryId) return { status: "error", message: "Choose a category." };
  if (!amount) return { status: "error", message: "Enter an amount." };
  if (!description) return { status: "error", message: "A description is required." };
  try {
    await apiFetch("/expenses", {
      method: "POST",
      body: {
        category_id: categoryId,
        amount,
        description,
        ...(spentAt ? { spent_at: spentAt } : {}),
      },
    });
    revalidatePath("/expenses");
    return done("Expense recorded.");
  } catch (error) {
    return fail(error);
  }
}

export async function createExpenseCategoryAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const name = str(formData, "name");
  const description = str(formData, "description");
  if (!name) return { status: "error", message: "Category name is required." };
  try {
    await apiFetch("/expense-categories", {
      method: "POST",
      body: { name, ...(description ? { description } : {}) },
    });
    revalidatePath("/expenses");
    return done("Expense category created.");
  } catch (error) {
    return fail(error);
  }
}

// --------------------------------------------------------------------------- //
// Reports
// --------------------------------------------------------------------------- //
export async function generateReportAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const year = Number(str(formData, "year"));
  const month = Number(str(formData, "month"));
  if (!year || !month) return { status: "error", message: "Choose a period." };
  try {
    await apiFetch("/reports/monthly/generate", {
      method: "POST",
      body: { year, month, send_email: formData.get("send_email") === "on" },
    });
    revalidatePath("/reports");
    return done("Report generation queued. It appears in the list when ready.");
  } catch (error) {
    return fail(error);
  }
}

export async function retryReportAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const reportId = str(formData, "report_id");
  if (!reportId) return { status: "error", message: "Missing report." };
  try {
    await apiFetch(`/reports/monthly/${reportId}/retry`, { method: "POST" });
    revalidatePath("/reports");
    return done("Retry queued.");
  } catch (error) {
    return fail(error);
  }
}

// --------------------------------------------------------------------------- //
// Sync conflicts
// --------------------------------------------------------------------------- //
export async function resolveSyncAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const operationId = str(formData, "operation_id");
  const action = str(formData, "action");
  const reason = str(formData, "reason");
  const password = str(formData, "password");
  if (!action) return { status: "error", message: "Choose a resolution." };
  if (!reason) return { status: "error", message: "A reason is required." };
  if (!password) return { status: "error", message: "Enter your password to authorise." };
  try {
    const reauthToken = await reauthenticate(password);
    await apiFetch(`/sync/operations/${operationId}/resolve`, {
      method: "POST",
      headers: { "X-Reauth-Token": reauthToken },
      body: {
        action,
        reason,
        override_stock: formData.get("override_stock") === "on",
      },
    });
    revalidatePath("/sync");
    return done("Conflict resolved.");
  } catch (error) {
    return fail(error);
  }
}

// --------------------------------------------------------------------------- //
// Notifications & scheduler
// --------------------------------------------------------------------------- //
export async function retryNotificationAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const notificationId = str(formData, "notification_id");
  if (!notificationId) return { status: "error", message: "Missing notification." };
  try {
    await apiFetch(`/notifications/${notificationId}/retry`, { method: "POST" });
    revalidatePath("/notifications");
    return done("Retry queued.");
  } catch (error) {
    return fail(error);
  }
}

export async function processDueNotificationsAction(): Promise<FormState> {
  try {
    await apiFetch("/notifications/process-due", { method: "POST" });
    revalidatePath("/notifications");
    return done("Due notifications processed.");
  } catch (error) {
    return fail(error);
  }
}

export async function runSchedulerAction(): Promise<FormState> {
  try {
    await apiFetch("/scheduler/run", { method: "POST" });
    revalidatePath("/notifications");
    return done("Scheduler cycle executed.");
  } catch (error) {
    return fail(error);
  }
}

// --------------------------------------------------------------------------- //
// Purchases
// --------------------------------------------------------------------------- //
export async function createPurchaseAction(
  _prev: FormState,
  formData: FormData,
): Promise<FormState> {
  const supplierId = str(formData, "supplier_id");
  const notes = str(formData, "notes");
  if (!supplierId) return { status: "error", message: "Choose a supplier." };

  const productIds = formData.getAll("item_product_id").map((value) => String(value).trim());
  const quantities = formData.getAll("item_quantity").map((value) => String(value).trim());
  const unitCosts = formData.getAll("item_unit_cost").map((value) => String(value).trim());

  const items: { product_id: string; quantity: string; unit_cost: string }[] = [];
  for (let index = 0; index < productIds.length; index += 1) {
    const productId = productIds[index];
    if (!productId) continue;
    const quantity = quantities[index] ?? "";
    const unitCost = unitCosts[index] ?? "";
    if (!quantity || Number(quantity) <= 0) {
      return { status: "error", message: "Enter a quantity greater than zero for each selected product." };
    }
    if (unitCost === "" || Number(unitCost) < 0) {
      return { status: "error", message: "Enter a unit cost of zero or more for each selected product." };
    }
    items.push({ product_id: productId, quantity, unit_cost: unitCost });
  }
  if (items.length === 0) {
    return { status: "error", message: "Add at least one product to the order." };
  }

  let purchaseId: string;
  try {
    const purchase = await apiFetch<{ id: string }>("/purchases", {
      method: "POST",
      body: {
        supplier_id: supplierId,
        items,
        ...(notes ? { notes } : {}),
        reason: "Created from web dashboard",
      },
    });
    purchaseId = purchase.id;
  } catch (error) {
    return fail(error);
  }
  revalidatePath("/purchases");
  redirect(`/purchases/${purchaseId}`);
}

export async function receivePurchaseAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const purchaseId = str(formData, "purchase_id");
  const note = str(formData, "note");
  if (!purchaseId) return { status: "error", message: "Missing purchase order." };

  const items = formData
    .getAll("purchase_item_id")
    .map((itemId) => ({
      purchase_item_id: String(itemId),
      quantity_received: str(formData, `quantity_${String(itemId)}`),
    }))
    .filter((item) => item.quantity_received && Number(item.quantity_received) > 0);

  if (items.length === 0) {
    return { status: "error", message: "Enter a received quantity for at least one item." };
  }

  try {
    await apiFetch(`/purchases/${purchaseId}/receive`, {
      method: "POST",
      body: { items, ...(note ? { note } : {}) },
    });
    revalidatePath("/purchases");
    revalidatePath(`/purchases/${purchaseId}`);
    return done("Goods received. Stock and average cost have been updated.");
  } catch (error) {
    return fail(error);
  }
}

export async function cancelPurchaseAction(_prev: FormState, formData: FormData): Promise<FormState> {
  const purchaseId = str(formData, "purchase_id");
  if (!purchaseId) return { status: "error", message: "Missing purchase order." };
  try {
    await apiFetch(`/purchases/${purchaseId}/cancel`, { method: "POST" });
    revalidatePath("/purchases");
    return done("Purchase order cancelled.");
  } catch (error) {
    return fail(error);
  }
}
