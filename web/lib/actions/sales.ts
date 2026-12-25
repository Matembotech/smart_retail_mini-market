"use server";

import { revalidatePath } from "next/cache";

import { ApiError, apiFetch } from "@/lib/api";

export type SaleActionState =
  | { status: "idle" }
  | { status: "error"; message: string }
  | { status: "done"; message: string };

/** Exchanges the owner's password for a short-lived re-authentication token. */
async function reauthenticate(password: string): Promise<string> {
  const data = await apiFetch<{ reauth_token: string }>("/auth/reauthenticate", {
    method: "POST",
    body: { password },
  });
  return data.reauth_token;
}

function toError(error: unknown): SaleActionState {
  if (error instanceof ApiError) return { status: "error", message: error.message };
  return { status: "error", message: "Unexpected error. Please try again." };
}

/**
 * One entry point for the sensitive owner actions on a sale:
 * void, refund and payment reconciliation. All require the password.
 */
export async function saleSensitiveAction(
  _previous: SaleActionState,
  formData: FormData,
): Promise<SaleActionState> {
  const operation = String(formData.get("operation") ?? "");
  const password = String(formData.get("password") ?? "");
  const saleId = String(formData.get("sale_id") ?? "");

  if (!password) return { status: "error", message: "Enter your password to authorise." };

  try {
    const reauthToken = await reauthenticate(password);
    const headers = { "X-Reauth-Token": reauthToken };

    if (operation === "void" || operation === "refund") {
      const reason = String(formData.get("reason") ?? "").trim();
      if (!reason) return { status: "error", message: "A reason is required." };
      const restock = formData.get("restock") === "on";
      await apiFetch(`/sales/${saleId}/${operation}`, {
        method: "POST",
        headers,
        body: { reason, restock },
      });
      revalidatePath("/sales");
      return {
        status: "done",
        message: operation === "void" ? "Sale voided." : "Sale refunded.",
      };
    }

    if (operation === "reconcile") {
      const paymentId = String(formData.get("payment_id") ?? "");
      const status = String(formData.get("payment_status") ?? "");
      const providerReference = String(formData.get("provider_reference") ?? "").trim();
      const note = String(formData.get("note") ?? "").trim();
      if (!paymentId || !["confirmed", "failed"].includes(status)) {
        return { status: "error", message: "Choose a reconciliation outcome." };
      }
      await apiFetch(`/payments/${paymentId}/reconcile`, {
        method: "POST",
        headers,
        body: {
          status,
          ...(providerReference ? { provider_reference: providerReference } : {}),
          ...(note ? { note } : {}),
        },
      });
      revalidatePath("/sales");
      return { status: "done", message: "Payment reconciled." };
    }

    return { status: "error", message: "Unknown operation." };
  } catch (error) {
    return toError(error);
  }
}
