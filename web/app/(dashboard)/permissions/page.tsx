import { PermissionEditor } from "@/components/permissions/permission-editor";
import { apiFetch } from "@/lib/api";
import type { UserSummary } from "@/lib/api-types";
import { initials } from "@/lib/format";
import { permissionGroups } from "@/lib/permissions";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Permissions · Smart Retail Management" };

export default async function PermissionsPage() {
  const employees = await apiFetch<UserSummary[]>("/employees");

  return (
    <>
      {employees.length === 0 ? (
        <section className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col items-center gap-sm text-center">
          <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
            admin_panel_settings
          </span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">No employees to configure</h2>
          <p className="font-body text-body-md text-light-on-surface-muted">
            Add employees first, then grant them capabilities here.
          </p>
        </section>
      ) : (
        employees.map((employee) => (
          <section
            key={employee.id}
            className="bg-light-surface-card border border-light-outline-variant rounded-lg p-xl shadow-sm flex flex-col gap-lg"
          >
            <header className="flex flex-wrap items-center gap-md border-b border-light-outline-variant pb-md">
              <span className="w-10 h-10 rounded-full bg-primary-container text-on-primary-container font-headline text-title-sm flex items-center justify-center">
                {initials(employee.full_name)}
              </span>
              <div>
                <h2 className="font-headline text-title-md text-light-on-surface">{employee.full_name}</h2>
                <p className="font-body text-body-sm text-light-on-surface-muted">
                  {employee.role.replace(/_/g, " ")}
                  {employee.username ? ` · @${employee.username}` : ""} ·{" "}
                  {employee.permissions.length} permissions
                </p>
              </div>
            </header>
            <PermissionEditor
              employeeId={employee.id}
              groups={permissionGroups}
              granted={employee.permissions}
              isOwner={employee.is_owner}
            />
          </section>
        ))
      )}
    </>
  );
}
