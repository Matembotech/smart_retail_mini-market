import { ActionDialog } from "@/components/action-dialog";
import { apiFetch } from "@/lib/api";
import {
  createEmployeeAction,
  deleteEmployeeAction,
  resetEmployeePasswordAction,
  updateEmployeeAction,
} from "@/lib/actions/forms";
import type { UserSummary } from "@/lib/api-types";
import { formatDateTime, initials } from "@/lib/format";
import { defaultEmployeePermissions, permissionGroups } from "@/lib/permissions";

/** Authenticated page: reads the session per request, so it blocks instead of prerendering. */
export const instant = false;

export const metadata = { title: "Employees · Smart Retail Management" };

export default async function EmployeesPage() {
  const employees = await apiFetch<UserSummary[]>("/employees");

  return (
    <section className="bg-light-surface-card border border-light-outline-variant rounded-lg shadow-sm overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-md px-lg py-md border-b border-light-outline-variant">
        <h1 className="font-headline text-headline-sm text-light-on-surface">Employees</h1>
        <div className="flex items-center gap-md">
          <p className="font-body text-body-sm text-light-on-surface-muted">
            {employees.filter((employee) => employee.is_active).length} active · {employees.length} total
          </p>
          <ActionDialog
            title="Add employee"
            triggerLabel="Add employee"
            action={createEmployeeAction}
            submitLabel="Create employee"
            showResultInDialog
            fields={[
              { name: "full_name", label: "Full name *", required: true },
              { name: "username", label: "Username", autoComplete: "off" },
              { name: "email", label: "Email", type: "email", autoComplete: "off" },
              { name: "phone", label: "Phone", autoComplete: "off" },
              {
                name: "password",
                label: "Password",
                type: "password",
                autoComplete: "new-password",
                placeholder: "Leave empty to generate a temporary password",
              },
              ...permissionGroups.flatMap((group) =>
                group.codes.map(([code, label]) => ({
                  kind: "checkbox" as const,
                  name: "permission",
                  label,
                  value: code,
                  defaultChecked: defaultEmployeePermissions.includes(code),
                })),
              ),
            ]}
          />
        </div>
      </header>

      {employees.length === 0 ? (
        <div className="p-xl flex flex-col items-center gap-sm text-center">
          <span className="material-symbols-outlined text-[32px] text-light-on-surface-muted" aria-hidden="true">
            group
          </span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">No employees yet</h2>
          <p className="font-body text-body-md text-light-on-surface-muted">
            Use Add employee to create the first staff account.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left font-body text-body-md">
            <thead>
              <tr className="bg-light-surface text-light-on-surface-muted font-label text-label-md">
                <th className="px-lg py-sm">Employee</th>
                <th className="px-lg py-sm">Role</th>
                <th className="px-lg py-sm">Username</th>
                <th className="px-lg py-sm">Account status</th>
                <th className="px-lg py-sm">Last login</th>
                <th className="px-lg py-sm">Permissions</th>
              </tr>
            </thead>
            <tbody>
              {employees.map((employee) => (
                <tr key={employee.id} className="border-t border-light-outline-variant">
                  <td className="px-lg py-sm">
                    <span className="inline-flex items-center gap-sm">
                      <span className="w-7 h-7 rounded-full bg-primary-container text-on-primary-container font-headline text-label-md flex items-center justify-center">
                        {initials(employee.full_name)}
                      </span>
                      {employee.full_name}
                    </span>
                  </td>
                  <td className="px-lg py-sm capitalize">{employee.role.replace(/_/g, " ")}</td>
                  <td className="px-lg py-sm font-mono text-mono-sm">
                    {employee.username ? `@${employee.username}` : "—"}
                  </td>
                  <td className="px-lg py-sm">
                    <span
                      className={`px-sm py-xs rounded-full font-label text-label-sm ${
                        employee.is_active
                          ? "bg-success-container text-on-success-container"
                          : "bg-neutral-container text-on-neutral-container"
                      }`}
                    >
                      {employee.account_status ?? (employee.is_active ? "active" : "inactive")}
                    </span>
                  </td>
                  <td className="px-lg py-sm">{formatDateTime(employee.last_login_at)}</td>
                  <td className="px-lg py-sm">
                    <span className="inline-flex items-center gap-md">
                      {employee.permissions.length}
                      <ActionDialog
                        title={`Edit ${employee.full_name}`}
                        triggerLabel="Edit"
                        triggerClass="font-label text-label-md text-primary hover:underline"
                        action={updateEmployeeAction}
                        hidden={{ user_id: employee.id }}
                        submitLabel="Save changes"
                        fields={[
                          { name: "full_name", label: "Full name", defaultValue: employee.full_name },
                          { name: "username", label: "Username", defaultValue: employee.username ?? "" },
                          { name: "email", label: "Email", type: "email", defaultValue: employee.email ?? "" },
                          { name: "phone", label: "Phone", defaultValue: employee.phone ?? "" },
                          {
                            kind: "checkbox",
                            name: "is_active",
                            label: "Account active",
                            defaultChecked: employee.is_active,
                          },
                        ]}
                      />
                      <ActionDialog
                        title={`Reset password for ${employee.full_name}`}
                        triggerLabel="Reset password"
                        triggerClass="font-label text-label-md text-primary hover:underline"
                        action={resetEmployeePasswordAction}
                        hidden={{ user_id: employee.id }}
                        submitLabel="Reset password"
                        showResultInDialog
                        fields={[
                          {
                            kind: "textarea",
                            name: "reason",
                            label: "Reason",
                            placeholder: "e.g. Employee forgot password",
                            defaultValue: "Password reset from web dashboard",
                          },
                        ]}
                      />
                      <ActionDialog
                        title={`Delete ${employee.full_name}`}
                        triggerLabel="Delete"
                        triggerClass="font-label text-label-md text-error hover:underline"
                        action={deleteEmployeeAction}
                        hidden={{ user_id: employee.id }}
                        submitLabel="Delete employee"
                        fields={[
                          {
                            kind: "textarea",
                            name: "reason",
                            label: "Reason",
                            placeholder: "e.g. Employee no longer works here",
                            defaultValue: "Deleted from web dashboard",
                          },
                          {
                            kind: "checkbox",
                            name: "confirm_delete",
                            label: "I understand this permanently deletes the employee account",
                            defaultChecked: false,
                          },
                        ]}
                      />
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
