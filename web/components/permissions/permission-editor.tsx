"use client";

import { useActionState } from "react";

import { setEmployeePermissionsAction } from "@/lib/actions/forms";
import type { PermissionGroup } from "@/lib/permissions";

const initialState = { status: "idle" as const };

/** Editable capability checkboxes for one employee (PUT /employees/{id}/permissions). */
export function PermissionEditor({
  employeeId,
  groups,
  granted,
  isOwner,
}: {
  employeeId: string;
  groups: PermissionGroup[];
  granted: string[];
  isOwner: boolean;
}) {
  const [state, formAction, pending] = useActionState(
    setEmployeePermissionsAction,
    initialState,
  );

  return (
    <form action={formAction} className="flex flex-col gap-lg">
      <input type="hidden" name="user_id" value={employeeId} />
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-lg">
        {groups.map((group) => (
          <fieldset key={group.title} className="flex flex-col gap-sm">
            <legend className="font-label text-label-md text-light-on-surface-muted uppercase tracking-wide mb-xs">
              {group.title}
            </legend>
            {group.codes.map(([code, label]) => (
              <label key={code} className="flex items-center gap-sm font-body text-body-sm">
                <input
                  type="checkbox"
                  name="permission"
                  value={code}
                  defaultChecked={isOwner || granted.includes(code)}
                  disabled={isOwner}
                  className="accent-primary"
                />
                <span className="text-light-on-surface">{label}</span>
              </label>
            ))}
          </fieldset>
        ))}
      </div>

      {state.status === "error" ? (
        <p role="alert" className="rounded-sm bg-error-container px-md py-sm font-body text-body-sm text-on-error-container">
          {state.message}
        </p>
      ) : null}
      {state.status === "done" ? (
        <p className="rounded-sm bg-success-container px-md py-sm font-body text-body-sm text-on-success-container">
          {state.message}
        </p>
      ) : null}

      {isOwner ? (
        <p className="font-body text-body-sm text-light-on-surface-muted">
          The owner always has every permission.
        </p>
      ) : (
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={pending}
            className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90 disabled:opacity-60"
          >
            {pending ? "Saving…" : "Save permissions"}
          </button>
        </div>
      )}
    </form>
  );
}
