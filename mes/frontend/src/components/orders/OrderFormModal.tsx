import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { errorMessage } from '../../api/client';
import { createOrder, updateOrder } from '../../api/endpoints';
import type { OrderCreate, OrderDetail, OrderUpdate } from '../../api/types';
import { useRecipes } from '../../hooks/useRecipes';
import { fmtInt } from '../../lib/format';
import { focusFirstInvalid } from '../../lib/forms';
import { Field } from '../ui/Controls';
import { Modal } from '../ui/Modal';
import { useToast } from '../ui/Toast';

interface OrderFormModalProps {
  open: boolean;
  onClose: () => void;
  /** Present when editing. */
  order?: OrderDetail;
}

interface FormState {
  recipe_code: string;
  target_units: string;
  priority: string;
  due_date: string;
  notes: string;
}

type Errors = Partial<Record<keyof FormState, string>>;

function initialState(order?: OrderDetail): FormState {
  return {
    recipe_code: order?.recipe_code ?? '',
    target_units: order ? String(order.target_units) : '',
    priority: order ? String(order.priority) : '0',
    due_date: order?.due_date ?? '',
    notes: order?.notes ?? '',
  };
}

function validate(f: FormState): Errors {
  const errors: Errors = {};
  if (!f.recipe_code) errors.recipe_code = 'Seleccione la receta.';
  const target = Number(f.target_units);
  if (!f.target_units.trim()) errors.target_units = 'Indique la cantidad objetivo.';
  else if (!Number.isInteger(target) || target <= 0) errors.target_units = 'Debe ser un número entero mayor que 0.';
  else if (target > 10_000_000) errors.target_units = 'Máximo 10.000.000 unidades.';
  const priority = Number(f.priority);
  if (!Number.isInteger(priority) || priority < 0 || priority > 100) errors.priority = 'Entero entre 0 y 100.';
  if (f.notes.length > 2000) errors.notes = 'Máximo 2.000 caracteres.';
  return errors;
}

export function OrderFormModal({ open, onClose, order }: OrderFormModalProps) {
  return (
    <Modal open={open} onClose={onClose} title={order ? `Editar orden ${order.code}` : 'Nueva orden de producción'}>
      <OrderForm order={order} onClose={onClose} />
    </Modal>
  );
}

function OrderForm({ order, onClose }: { order?: OrderDetail; onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const recipes = useRecipes();
  const [form, setForm] = useState<FormState>(() => initialState(order));
  const [errors, setErrors] = useState<Errors>({});

  const isFinal = order ? order.status === 'COMPLETED' || order.status === 'CANCELLED' : false;
  const recipeLocked = order ? order.status !== 'DRAFT' : false;

  const mutation = useMutation({
    mutationFn: async (f: FormState) => {
      const notes = f.notes.trim() ? f.notes.trim() : null;
      if (!order) {
        const body: OrderCreate = {
          recipe_code: f.recipe_code,
          target_units: Number(f.target_units),
          priority: Number(f.priority),
          due_date: f.due_date || null,
          notes,
        };
        return createOrder(body);
      }
      const body: OrderUpdate = isFinal
        ? { notes }
        : {
            target_units: Number(f.target_units),
            priority: Number(f.priority),
            due_date: f.due_date || null,
            notes,
            ...(recipeLocked ? {} : { recipe_code: f.recipe_code }),
          };
      return updateOrder(order.id, body);
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.setQueryData(['orders', 'detail', saved.id], saved);
      toast.success(order ? `Orden ${saved.code} actualizada.` : `Orden ${saved.code} creada en borrador.`);
      onClose();
      if (!order) navigate(`/ordenes/${saved.id}`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const set = (key: keyof FormState) => (value: string) => setForm((f) => ({ ...f, [key]: value }));

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const found = validate(form);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      focusFirstInvalid(e.currentTarget);
      return;
    }
    mutation.mutate(form);
  };

  const selected = recipes.data?.find((r) => r.code === form.recipe_code);

  return (
    <form onSubmit={onSubmit} noValidate>
      <div className="modal__body">
        {isFinal ? (
          <p className="notice">La orden está {order?.status === 'COMPLETED' ? 'completada' : 'cancelada'}: solo se pueden editar las notas.</p>
        ) : null}
        <div className="form-grid">
          <Field
            label="Receta"
            name="recipe_code"
            className="span-2"
            error={errors.recipe_code}
            hint={recipeLocked ? 'La receta solo se puede cambiar mientras la orden está en borrador.' : undefined}
          >
            {(p) => (
              <select
                {...p}
                value={form.recipe_code}
                onChange={(e) => set('recipe_code')(e.target.value)}
                disabled={recipeLocked || recipes.isPending}
              >
                <option value="">{recipes.isPending ? 'Cargando recetas…' : 'Seleccione una receta'}</option>
                {recipes.data?.map((r) => (
                  <option key={r.code} value={r.code}>
                    {`${r.code}: ${r.name ?? ''}`}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field
            label="Cantidad objetivo (u)"
            name="target_units"
            error={errors.target_units}
            hint={selected?.target_units ? `Meta de un lote estándar: ${fmtInt(selected.target_units)} u` : undefined}
          >
            {(p) => (
              <input
                {...p}
                type="number"
                inputMode="numeric"
                min={1}
                step={1}
                value={form.target_units}
                onChange={(e) => set('target_units')(e.target.value)}
                disabled={isFinal}
              />
            )}
          </Field>
          <Field label="Prioridad" name="priority" error={errors.priority} hint="0 a 100. Las de mayor prioridad se listan primero.">
            {(p) => (
              <input
                {...p}
                type="number"
                inputMode="numeric"
                min={0}
                max={100}
                step={1}
                value={form.priority}
                onChange={(e) => set('priority')(e.target.value)}
                disabled={isFinal}
              />
            )}
          </Field>
          <Field label="Fecha compromiso" name="due_date" error={errors.due_date}>
            {(p) => (
              <input
                {...p}
                type="date"
                value={form.due_date}
                onChange={(e) => set('due_date')(e.target.value)}
                disabled={isFinal}
              />
            )}
          </Field>
          <Field label="Notas" name="notes" className="span-2" error={errors.notes}>
            {(p) => (
              <textarea {...p} value={form.notes} maxLength={2000} onChange={(e) => set('notes')(e.target.value)} />
            )}
          </Field>
        </div>
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cancelar
        </button>
        <button type="submit" className="btn btn--primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Guardando…' : order ? 'Guardar cambios' : 'Crear orden'}
        </button>
      </div>
    </form>
  );
}
