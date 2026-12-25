import { ActionDialog } from "@/components/action-dialog";
import { apiFetch } from "@/lib/api";
import { createSupplierAction, updateSupplierAction } from "@/lib/actions/forms";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Suppliers · Smart Retail Management" };

type Supplier = {
  id: string;
  name: string;
  contact_name: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  is_active: boolean;
};

export default async function SuppliersPage() {
  const suppliers = await apiFetch<Supplier[]>("/suppliers");

  return (
    <>
      <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-lg shadow-sm flex items-center justify-between gap-md">
        <h1 className="font-headline text-headline-sm text-light-on-surface">Suppliers</h1>
        <div className="flex items-center gap-md">
          <p className="font-body text-body-sm text-light-on-surface-muted">
            {suppliers.length} registered
          </p>
          <ActionDialog
            title="Add supplier"
            triggerLabel="Add supplier"
            action={createSupplierAction}
            submitLabel="Add supplier"
            fields={[
              { name: "name", label: "Supplier name *", required: true },
              { name: "contact_name", label: "Contact person" },
              { name: "phone", label: "Phone" },
              { name: "email", label: "Email", type: "email" },
              { name: "address", label: "Address" },
            ]}
          />
        </div>
      </section>

      {suppliers.length === 0 ? (
        <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col items-center gap-sm text-center">
          <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
            local_shipping
          </span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">No suppliers yet</h2>
          <p className="font-body text-body-md text-light-on-surface-muted">
            Add a supplier with the button above, then create a purchase order for them.
          </p>
        </section>
      ) : (
        <section aria-label="Supplier list" className="grid grid-cols-1 md:grid-cols-2 gap-lg">
          {suppliers.map((supplier) => (
            <article
              key={supplier.id}
              className="bg-light-surface-card border border-light-outline-variant rounded-lg p-lg shadow-sm flex flex-col gap-sm"
            >
              <div className="flex items-start justify-between gap-sm">
                <h2 className="font-headline text-title-md text-light-on-surface">{supplier.name}</h2>
                <span
                  className={`px-sm py-xs rounded-full font-label text-label-sm ${
                    supplier.is_active
                      ? "bg-success-container text-on-success-container"
                      : "bg-neutral-container text-on-neutral-container"
                  }`}
                >
                  {supplier.is_active ? "Active" : "Inactive"}
                </span>
              </div>
              <p className="font-body text-body-sm text-light-on-surface-muted">
                {supplier.contact_name ? `${supplier.contact_name} · ` : ""}
                {supplier.address ?? "No address"}
              </p>
              <div className="flex flex-wrap gap-md font-body text-body-sm text-light-on-surface">
                {supplier.phone ? <span>Phone: {supplier.phone}</span> : null}
                {supplier.email ? <span>Email: {supplier.email}</span> : null}
              </div>
              <div className="flex justify-end border-t border-light-outline-variant pt-sm">
                <ActionDialog
                  title={`Edit ${supplier.name}`}
                  triggerLabel="Edit supplier"
                  triggerClass="font-label text-label-md text-primary hover:underline"
                  action={updateSupplierAction}
                  hidden={{ supplier_id: supplier.id }}
                  submitLabel="Save changes"
                  fields={[
                    { name: "name", label: "Supplier name *", required: true, defaultValue: supplier.name },
                    { name: "contact_name", label: "Contact person", defaultValue: supplier.contact_name ?? "" },
                    { name: "phone", label: "Phone", defaultValue: supplier.phone ?? "" },
                    { name: "email", label: "Email", type: "email", defaultValue: supplier.email ?? "" },
                    { name: "address", label: "Address", defaultValue: supplier.address ?? "" },
                    {
                      kind: "checkbox",
                      name: "is_active",
                      label: "Supplier active",
                      defaultChecked: supplier.is_active,
                    },
                  ]}
                />
              </div>
            </article>
          ))}
        </section>
      )}
    </>
  );
}
