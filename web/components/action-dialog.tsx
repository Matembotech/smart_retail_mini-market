"use client";

import { useActionState, useEffect, useRef, useState } from "react";

import { useToast } from "./toast";

/** Shared result shape for every dialog action. */
export type FormState = { status: "idle" | "error" | "done"; message?: string };

export type DialogField =
  | {
      kind?: "input";
      name: string;
      label: string;
      type?: "text" | "number" | "password" | "date" | "email";
      required?: boolean;
      defaultValue?: string;
      placeholder?: string;
      autoComplete?: string;
      min?: string;
      step?: string;
    }
  | {
      kind: "select";
      name: string;
      label: string;
      options: { value: string; label: string }[];
      required?: boolean;
      defaultValue?: string;
    }
  | {
      kind: "textarea";
      name: string;
      label: string;
      required?: boolean;
      defaultValue?: string;
      placeholder?: string;
      rows?: number;
    }
  | {
      kind: "checkbox";
      name: string;
      label: string;
      value?: string;
      defaultChecked?: boolean;
    };

const initialState: FormState = { status: "idle" };
const inputClass =
  "w-full rounded-sm border border-light-outline-variant bg-light-surface px-md py-sm font-body text-body-md text-light-on-surface focus:border-primary focus:ring-1 focus:ring-primary";
const labelClass = "flex flex-col gap-xs font-label text-label-md text-light-on-surface";

function Field({ field }: { field: DialogField }) {
  if (field.kind === "checkbox") {
    return (
      <label className="flex items-center gap-sm font-body text-body-md text-light-on-surface">
        <input
          type="checkbox"
          name={field.name}
          value={field.value}
          defaultChecked={field.defaultChecked}
          className="accent-primary"
        />
        {field.label}
      </label>
    );
  }
  return (
    <label className={labelClass}>
      {field.label}
      {field.kind === "select" ? (
        <select
          name={field.name}
          required={field.required}
          defaultValue={field.defaultValue ?? ""}
          className={inputClass}
        >
          {!field.required ? <option value="">None</option> : null}
          {field.options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      ) : field.kind === "textarea" ? (
        <textarea
          name={field.name}
          rows={field.rows ?? 2}
          required={field.required}
          defaultValue={field.defaultValue}
          placeholder={field.placeholder}
          className={inputClass}
        />
      ) : (
        <input
          name={field.name}
          type={field.type ?? "text"}
          required={field.required}
          defaultValue={field.defaultValue}
          placeholder={field.placeholder}
          autoComplete={field.autoComplete}
          min={field.min}
          step={field.step}
          className={inputClass}
        />
      )}
    </label>
  );
}

function DialogForm({
  action,
  hidden,
  fields,
  submitLabel,
  showResultInDialog = false,
  onClose,
  onSuccess,
}: {
  action: (state: FormState, formData: FormData) => Promise<FormState>;
  hidden: Record<string, string>;
  fields: DialogField[];
  submitLabel: string;
  showResultInDialog?: boolean;
  onClose: () => void;
  onSuccess?: (message: string) => void;
}) {
  const [state, formAction, pending] = useActionState(action, initialState);
  const { toast } = useToast();

  useEffect(() => {
    if (state.status !== "done") return;
    if (state.message) {
      if (!showResultInDialog) {
        toast(state.message, "success");
      }
      onSuccess?.(state.message);
    }
    if (!showResultInDialog) {
      onClose();
    }
  }, [state, toast, onSuccess, onClose, showResultInDialog]);

  if (showResultInDialog && state.status === "done") {
    return (
      <div className="flex flex-col gap-lg p-xl">
        <div className="rounded-md bg-success-container px-lg py-md font-body text-body-md text-on-success-container select-text break-words">
          {state.message}
        </div>
        <div className="flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90"
          >
            Done
          </button>
        </div>
      </div>
    );
  }

  return (
    <form action={formAction} className="flex flex-col gap-lg p-xl">
      {Object.entries(hidden).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      {fields.map((field, index) => (
        <Field key={`${field.name}-${index}`} field={field} />
      ))}
      {state.status === "error" ? (
        <p
          role="alert"
          className="rounded-sm bg-error-container px-md py-sm font-body text-body-sm text-on-error-container"
        >
          {state.message}
        </p>
      ) : null}
      <div className="flex justify-end gap-md">
        <button
          type="button"
          onClick={onClose}
          className="inline-flex items-center rounded-sm border border-light-outline-variant px-lg py-sm font-label text-label-lg text-light-on-surface hover:bg-light-surface-muted"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={pending}
          className="inline-flex items-center rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90 disabled:opacity-60"
        >
          {pending ? "Working…" : submitLabel}
        </button>
      </div>
    </form>
  );
}

/**
 * Generic modal for a server action: a trigger button, hidden inputs and a
 * declarative field list. Resets every time it is opened.
 */
export function ActionDialog({
  title,
  triggerLabel,
  triggerClass,
  action,
  hidden = {},
  fields,
  submitLabel = "Save",
  showResultInDialog = false,
  onSuccess,
}: {
  title: string;
  triggerLabel: string;
  triggerClass?: string;
  action: (state: FormState, formData: FormData) => Promise<FormState>;
  hidden?: Record<string, string>;
  fields: DialogField[];
  submitLabel?: string;
  showResultInDialog?: boolean;
  onSuccess?: (message: string) => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [instance, setInstance] = useState(0);

  function open() {
    setInstance((value) => value + 1);
    dialogRef.current?.showModal();
  }
  function close() {
    dialogRef.current?.close();
  }

  return (
    <>
      <button
        type="button"
        onClick={open}
        className={
          triggerClass ??
          "inline-flex items-center gap-xs rounded-sm bg-primary px-lg py-sm font-label text-label-lg text-on-primary hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-secondary"
        }
      >
        {triggerLabel}
      </button>

      <dialog
        ref={dialogRef}
        aria-label={title}
        className="w-full max-w-[448px] max-h-[90vh] overflow-y-auto rounded-lg border border-light-outline-variant bg-light-surface-card p-0 shadow-xl backdrop:bg-black/40"
      >
        <div className="flex items-center justify-between border-b border-light-outline-variant px-xl py-lg">
          <h2 className="font-headline text-headline-sm text-light-on-surface">{title}</h2>
          <button
            type="button"
            onClick={close}
            aria-label="Close"
            className="w-8 h-8 rounded-sm inline-flex items-center justify-center text-light-on-surface-muted hover:bg-light-surface-muted"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>
        <DialogForm
          key={instance}
          action={action}
          hidden={hidden}
          fields={fields}
          submitLabel={submitLabel}
          showResultInDialog={showResultInDialog}
          onClose={close}
          onSuccess={onSuccess}
        />
      </dialog>
    </>
  );
}
