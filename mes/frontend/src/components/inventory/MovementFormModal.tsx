import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { errorMessage } from '../../api/client';
import { createMovement, getStock } from '../../api/endpoints';
import type { MovementType } from '../../api/types';
import { fmtQty } from '../../lib/format';
import { focusFirstInvalid } from '../../lib/forms';
import { MOVEMENT_LABEL } from '../../lib/labels';
import { Field } from '../ui/Controls';
import { Modal } from '../ui/Modal';
import { useToast } from '../ui/Toast';

const TYPES: { value: MovementType; hint: string }[] = [
  { value: 'IN', hint: 'Recepción de material o producción terminada.' },
  { value: 'OUT', hint: 'Consumo, despacho o baja.' },
  { value: 'ADJUST', hint: 'Corrección por conteo físico.' },
];

interface FormState {
  item_id: string;
  type: MovementType;
  quantity: string;
  reason: string;
  ref: string;
}

type Errors = Partial<Record<keyof FormState, string>>;

function num(v: string): number {
  return Number(v.replace(',', '.'));
}

interface Props {
  open: boolean;
  onClose: () => void;
  itemId?: number;
}

export function MovementFormModal({ open, onClose, itemId }: Props) {
  return (
    <Modal open={open} onClose={onClose} title="Registrar movimiento de inventario">
      <MovementForm onClose={onClose} itemId={itemId} />
    </Modal>
  );
}

function MovementForm({ onClose, itemId }: { onClose: () => void; itemId?: number }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const stock = useQuery({ queryKey: ['inventory', 'stock'], queryFn: ({ signal }) => getStock(signal) });
  const [form, setForm] = useState<FormState>({
    item_id: itemId ? String(itemId) : '',
    type: 'IN',
    quantity: '',
    reason: '',
    ref: '',
  });
  const [errors, setErrors] = useState<Errors>({});

  const items = stock.data?.items ?? [];
  const item = items.find((i) => String(i.id) === form.item_id);
  const qty = num(form.quantity);
  const qtyValid = form.quantity.trim() !== '' && Number.isFinite(qty);
  const delta = !qtyValid ? null : form.type === 'OUT' ? -qty : qty;
  const resulting = item && delta !== null ? item.current_stock + delta : null;

  const mutation = useMutation({
    mutationFn: (f: FormState) =>
      createMovement({
        item_id: Number(f.item_id),
        type: f.type,
        quantity: num(f.quantity),
        reason: f.reason.trim() || null,
        ref: f.ref.trim() || null,
      }),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ['inventory'] });
      toast.success(
        `${MOVEMENT_LABEL[res.type]} ${res.type === 'ADJUST' ? 'registrado' : 'registrada'}: ${res.item_name}, nuevo stock ${fmtQty(res.new_stock)} ${res.uom}.`,
      );
      onClose();
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const found: Errors = {};
    if (!form.item_id) found.item_id = 'Seleccione el ítem.';
    if (!qtyValid) found.quantity = 'Indique la cantidad.';
    else if (form.type === 'ADJUST' && qty === 0) found.quantity = 'El ajuste debe ser distinto de 0.';
    else if (form.type !== 'ADJUST' && qty <= 0) found.quantity = 'La cantidad debe ser mayor que 0.';
    else if (resulting !== null && resulting < 0) found.quantity = 'El stock quedaría negativo.';
    if (form.reason.length > 300) found.reason = 'Máximo 300 caracteres.';
    if (form.ref.length > 100) found.ref = 'Máximo 100 caracteres.';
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
        <Field label="Ítem" name="item_id" error={errors.item_id}>
          {(p) => (
            <select {...p} value={form.item_id} onChange={(e) => set('item_id', e.target.value)} disabled={stock.isPending}>
              <option value="">{stock.isPending ? 'Cargando ítems…' : 'Seleccione un ítem'}</option>
              {items.map((i) => (
                <option key={i.id} value={i.id}>
                  {`${i.sku}: ${i.name} (${fmtQty(i.current_stock)} ${i.uom})`}
                </option>
              ))}
            </select>
          )}
        </Field>

        <fieldset>
          <legend>Tipo de movimiento</legend>
          <div className="radio-row">
            {TYPES.map((t) => (
              <label key={t.value} className="radio-pill">
                <input
                  type="radio"
                  name="movement-type"
                  value={t.value}
                  checked={form.type === t.value}
                  onChange={() => set('type', t.value)}
                />
                {MOVEMENT_LABEL[t.value]}
              </label>
            ))}
          </div>
          <p className="field__hint" style={{ marginTop: 6 }}>
            {TYPES.find((t) => t.value === form.type)?.hint}
          </p>
        </fieldset>

        {form.type === 'ADJUST' ? (
          <div className="notice">
            <span>
              El ajuste es un <strong>delta con signo</strong> sobre el stock actual: use un valor positivo para sumar
              (por ejemplo 5) y negativo para restar (por ejemplo -3). No es el stock final.
            </span>
          </div>
        ) : null}

        <div className="form-grid">
          <Field
            label={form.type === 'ADJUST' ? 'Ajuste (+/-)' : 'Cantidad'}
            name="quantity"
            error={errors.quantity}
            hint={item ? `Unidad: ${item.uom}` : undefined}
          >
            {(p) => (
              <input
                {...p}
                type="number"
                inputMode="decimal"
                step="any"
                min={form.type === 'ADJUST' ? undefined : 0}
                value={form.quantity}
                onChange={(e) => set('quantity', e.target.value)}
              />
            )}
          </Field>
          <div className="field">
            <span className="field__label">Stock resultante</span>
            <span
              className={resulting !== null && resulting < 0 ? 'range-bad tabular' : 'tabular'}
              aria-live="polite"
              style={{ paddingTop: 8 }}
            >
              {item
                ? `${fmtQty(item.current_stock)} → ${resulting !== null ? fmtQty(resulting) : '…'} ${item.uom}`
                : 'Seleccione un ítem'}
            </span>
          </div>
          <Field label="Motivo" name="reason" error={errors.reason} className="span-2">
            {(p) => (
              <input
                {...p}
                type="text"
                maxLength={300}
                placeholder="Ej. Recepción de proveedor…"
                value={form.reason}
                onChange={(e) => set('reason', e.target.value)}
              />
            )}
          </Field>
          <Field label="Referencia" name="ref" error={errors.ref} hint="Factura, remisión u orden relacionada." className="span-2">
            {(p) => (
              <input
                {...p}
                type="text"
                maxLength={100}
                spellCheck={false}
                value={form.ref}
                onChange={(e) => set('ref', e.target.value)}
              />
            )}
          </Field>
        </div>
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cancelar
        </button>
        <button type="submit" className="btn btn--primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Registrando…' : `Registrar ${MOVEMENT_LABEL[form.type].toLowerCase()}`}
        </button>
      </div>
    </form>
  );
}
