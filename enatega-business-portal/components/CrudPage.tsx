"use client";

import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { useCurrency } from "@/lib/currency";

export type CrudField = {
  name: string;
  label: string;
  type?: "text" | "number" | "select";
  options?: string[];
  createOnly?: boolean;
  updateOnly?: boolean;
  form?: boolean;
  required?: boolean;
};

type Item = { id: string };

type Props<T extends Item> = {
  title: string;
  fields: CrudField[];
  load: () => Promise<T[]>;
  create: (input: Record<string, string>) => Promise<unknown>;
  update: (id: string, input: Record<string, string>) => Promise<unknown>;
  remove?: (id: string) => Promise<unknown>;
  prepare?: (input: Record<string, string>) => Record<string, string>;
};

export default function CrudPage<T extends Item>({
  title,
  fields,
  load,
  create,
  update,
  remove,
  prepare,
}: Props<T>) {
  const formFields = fields.filter((field) => field.form !== false);
  const { formatCurrency } = useCurrency();
  const empty = Object.fromEntries(formFields.map((field) => [field.name, field.options?.[0] ?? ""]));
  const [items, setItems] = useState<T[]>([]);
  const [form, setForm] = useState<Record<string, string>>(empty);
  const [editing, setEditing] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function refresh() {
    setError("");
    try {
      setItems(await load());
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "No se pudieron cargar los datos.");
    }
  }

  useEffect(() => { void refresh(); }, []);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const input = prepare ? prepare(form) : form;
      if (editing) await update(editing, input);
      else await create(input);
      setForm(empty);
      setEditing(null);
      await refresh();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  async function deleteItem(id: string) {
    setBusy(true);
    setError("");
    try {
      await remove?.(id);
      await refresh();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "No se pudo eliminar.");
    } finally {
      setBusy(false);
    }
  }

  function edit(item: T) {
    setEditing(item.id);
    setForm(Object.fromEntries(formFields.map((field) => [field.name, String((item as unknown as Record<string, unknown>)[field.name] ?? "")])));
  }

  const visibleFormFields = formFields.filter((field) =>
    editing ? !field.createOnly : !field.updateOnly,
  );

  function displayValue(item: T, field: CrudField) {
    const record = item as Record<string, unknown>;
    const value = record[field.name];
    if (
      field.name === "price" ||
      field.name === "deliveryRate" ||
      field.name === "minimumOrder" ||
      (field.name === "discountValue" && record.discountType === "FIXED")
    ) {
      return formatCurrency(
        typeof value === "string" || typeof value === "number"
          ? value
          : undefined,
      );
    }
    return String(value ?? "");
  }

  return (
    <section>
      <h2>{title}</h2>
      {error && <p className="error" role="alert">{error}</p>}
      <form className="card inline-form" onSubmit={submit}>
        {visibleFormFields.map((field) => (
          <label key={field.name}>
            {field.label}
            {field.type === "select" ? (
              <select value={form[field.name]} onChange={(e) => setForm({ ...form, [field.name]: e.target.value })}>
                {field.options?.map((option) => <option key={option} value={option}>{option}</option>)}
              </select>
            ) : (
              <input type={field.type ?? "text"} value={form[field.name]} onChange={(e) => setForm({ ...form, [field.name]: e.target.value })} required={field.required !== false} />
            )}
          </label>
        ))}
        <button className="button" disabled={busy}>{editing ? "Guardar cambios" : "Agregar"}</button>
        {editing && <button type="button" className="button secondary" onClick={() => { setEditing(null); setForm(empty); }}>Cancelar</button>}
      </form>
      <div className="card table-wrap">
        <table>
          <thead><tr>{fields.map((field) => <th key={field.name}>{field.label}</th>)}<th>Acciones</th></tr></thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                {fields.map((field) => <td key={field.name}>{displayValue(item, field)}</td>)}
                <td><div className="actions">
                  <button className="button secondary" disabled={busy} onClick={() => edit(item)}>Editar</button>
                  {remove && <button className="button danger" disabled={busy} onClick={() => void deleteItem(item.id)}>Eliminar</button>}
                </div></td>
              </tr>
            ))}
            {!items.length && <tr><td colSpan={fields.length + 1} className="muted">No hay registros.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  );
}
