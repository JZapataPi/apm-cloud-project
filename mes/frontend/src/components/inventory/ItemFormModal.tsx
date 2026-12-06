import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { errorMessage } from '../../api/client';
import { createItem, updateItem } from '../../api/endpoints';
import type { Category, InventoryItem } from '../../api/types';
import { CATEGORY_LABEL } from '../../lib/labels';
import { focusFirstInvalid } from '../../lib/forms';
import { Field } from '../ui/Controls';
import { Modal } from '../ui/Modal';
import { useToast } from '../ui/Toast';

const SKU_RE = /^[A-Za-z0-9._-]+$/;
const CATEGORIES = Object.keys(CATEGORY_LABEL) as Category[];

interface FormState {
  sku: string;
  name: string;
  category: Category;
  uom: string;
  current_stock: string;
  min_stock: string;
  unit_cost: string;
}

type Errors = Partial<Record<keyof FormState, string>>;

function num(v: string): number {
  return Number(v.replace(',', '.'));
}

function initial(item?: InventoryItem): FormState {
  return {
    sku: item?.sku ?? '',
    name: item?.name ?? '',
    category: item?.category ?? 'materia_prima',
    uom: item?.uom ?? '',
    current_stock: item ? String(item.current_stock) : '0',
    min_stock: item ? String(item.min_stock) : '0',
    unit_cost: item?.unit_cost != null ? String(item.unit_cost) : '',
  };
}

function validate(f: FormState, editing: boolean): Errors {
  const e: Errors = {};
  if (!f.sku.trim()) e.sku = 'Indique el SKU.';
  else if (!SKU_RE.test(f.sku.trim())) e.sku = 'Solo letras, números, punto, guion y guion bajo.';
  if (!f.name.trim()) e.name = 'Indique el nombre.';
  if (!f.uom.trim()) e.uom = 'Indique la unidad (L, kg, und…).';
  else if (f.uom.trim().length > 16) e.uom = 'Máximo 16 caracteres.';
  const nonNegative = (key: keyof FormState, required: boolean) => {
    const raw = f[key].trim();
    if (!raw) {
      if (required) e[key] = 'Requerido.';
      return;
    }
    const n = num(raw);
    if (!Number.isFinite(n) || n < 0) e[key] = 'Número mayor o igual a 0.';
  };
  if (!editing) nonNegative('current_stock', true);
  nonNegative('min_stock', true);
  nonNegative('unit_cost', false);
  return e;
}

export function ItemFormModal({ open, onClose, item }: { open: boolean; onClose: () => void; item?: InventoryItem }) {
  return (
    <Modal open={open} onClose={onClose} title={item ? `Editar ${item.name}` : 'Nuevo ítem de inventario'}>
      <ItemForm item={item} onClose={onClose} />
    </Modal>
  );
}

function ItemForm({ item, onClose }: { item?: InventoryItem; onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<FormState>(() => initial(item));
  const [errors, setErrors] = useState<Errors>({});

  const mutation = useMutation({
    mutationFn: (f: FormState) => {
      const unitCost = f.unit_cost.trim() ? num(f.unit_cost) : null;
      if (item) {
        return updateItem(item.id, {
          sku: f.sku.trim(),
          name: f.name.trim(),
          category: f.category,
          uom: f.uom.trim(),
          min_stock: num(f.min_stock),
          unit_cost: unitCost,
        });
      }
      return createItem({
        sku: f.sku.trim(),
        name: f.name.trim(),
        category: f.category,
        uom: f.uom.trim(),
        current_stock: num(f.current_stock),
        min_stock: num(f.min_stock),
        unit_cost: unitCost,
      });
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ['inventory'] });
      toast.success(item ? `Ítem ${saved.sku} actualizado.` : `Ítem ${saved.sku} creado.`);
      onClose();
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const set = (key: keyof FormState) => (value: string) => setForm((f) => ({ ...f, [key]: value }));

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const found = validate(form, Boolean(item));
    setErrors(found);
    if (Object.keys(found).length > 0) {
      focusFirstInvalid(e.currentTarget);
      return;
    }
    mutation.mutate(form);
  };

  return (
    <form onSubmit={onSubmit} noValidate>
      <div className="modal__body">
        <div className="form-grid">
          <Field label="SKU" name="sku" error={errors.sku} hint="Código único, por ejemplo MP-LECHE.">
            {(p) => (
              <input
                {...p}
                type="text"
                spellCheck={false}
                maxLength={64}
                value={form.sku}
                onChange={(e) => set('sku')(e.target.value)}
              />
            )}
          </Field>
          <Field label="Categoría" name="category" error={errors.category}>
            {(p) => (
              <select {...p} value={form.category} onChange={(e) => set('category')(e.target.value)}>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {CATEGORY_LABEL[c]}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field label="Nombre" name="name" className="span-2" error={errors.name}>
            {(p) => <input {...p} type="text" maxLength={200} value={form.name} onChange={(e) => set('name')(e.target.value)} />}
          </Field>
          <Field label="Unidad de medida" name="uom" error={errors.uom} hint="L, kg, und…">
            {(p) => <input {...p} type="text" maxLength={16} value={form.uom} onChange={(e) => set('uom')(e.target.value)} />}
          </Field>
          <Field label="Costo unitario (COP)" name="unit_cost" error={errors.unit_cost}>
            {(p) => (
              <input
                {...p}
                type="number"
                inputMode="decimal"
                min={0}
                step="any"
                value={form.unit_cost}
                onChange={(e) => set('unit_cost')(e.target.value)}
              />
            )}
          </Field>
          {item ? null : (
            <Field label="Stock inicial" name="current_stock" error={errors.current_stock} hint="Se registra como entrada “Stock inicial”.">
              {(p) => (
                <input
                  {...p}
                  type="number"
                  inputMode="decimal"
                  min={0}
                  step="any"
                  value={form.current_stock}
                  onChange={(e) => set('current_stock')(e.target.value)}
                />
              )}
            </Field>
          )}
          <Field label="Stock mínimo" name="min_stock" error={errors.min_stock} hint="Por debajo de este valor se marca la alerta.">
            {(p) => (
              <input
                {...p}
                type="number"
                inputMode="decimal"
                min={0}
                step="any"
                value={form.min_stock}
                onChange={(e) => set('min_stock')(e.target.value)}
              />
            )}
          </Field>
        </div>
        {item ? (
          <p className="notice">El stock actual no se edita aquí: registre una entrada, salida o ajuste en Movimientos.</p>
        ) : null}
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cancelar
        </button>
        <button type="submit" className="btn btn--primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Guardando…' : item ? 'Guardar cambios' : 'Crear ítem'}
        </button>
      </div>
    </form>
  );
}
