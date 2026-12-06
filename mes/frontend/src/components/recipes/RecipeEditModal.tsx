import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { errorMessage } from '../../api/client';
import { updateRecipe } from '../../api/endpoints';
import type { RecipeDetail, RecipeUpdate, RouteCode } from '../../api/types';
import { fmtDec1 } from '../../lib/format';
import { focusFirstInvalid } from '../../lib/forms';
import { ROUTE_LABEL } from '../../lib/labels';
import { Icon } from '../Icon';
import { Field } from '../ui/Controls';
import { Modal } from '../ui/Modal';
import { useToast } from '../ui/Toast';

interface FormState {
  name: string;
  route: string;
  fill_ml: string;
  speed_nominal: string;
  speed_ref_twin: string;
  target_units: string;
  units_per_box: string;
  flavor: string;
  presentation: string;
  fruit: string;
  sugar_pct: string;
}

type Errors = Partial<Record<keyof FormState, string>>;

const str = (v: number | string | null) => (v === null ? '' : String(v));

function initial(r: RecipeDetail): FormState {
  return {
    name: r.name ?? '',
    route: r.route ?? 'bags',
    fill_ml: str(r.fill_ml),
    speed_nominal: str(r.speed_nominal),
    speed_ref_twin: str(r.speed_ref_twin),
    target_units: str(r.target_units),
    units_per_box: str(r.units_per_box),
    flavor: r.flavor ?? '',
    presentation: r.presentation ?? '',
    fruit: r.fruit ?? '',
    sugar_pct: str(r.sugar_pct),
  };
}

function num(v: string): number {
  return Number(v.replace(',', '.'));
}

function validate(f: FormState): Errors {
  const e: Errors = {};
  if (!f.name.trim()) e.name = 'Indique el nombre.';
  const positiveInt = (key: keyof FormState, label: string) => {
    const n = num(f[key]);
    if (!f[key].trim() || !Number.isInteger(n) || n <= 0) e[key] = `${label}: entero mayor que 0.`;
  };
  positiveInt('fill_ml', 'Llenado');
  positiveInt('target_units', 'Meta');
  positiveInt('units_per_box', 'Unidades por caja');
  const sn = num(f.speed_nominal);
  if (!f.speed_nominal.trim() || !Number.isFinite(sn) || sn < 0) e.speed_nominal = 'Número mayor o igual a 0.';
  const st = num(f.speed_ref_twin);
  if (!f.speed_ref_twin.trim() || !Number.isFinite(st) || st <= 0) e.speed_ref_twin = 'Número mayor que 0.';
  if (f.sugar_pct.trim()) {
    const s = num(f.sugar_pct);
    if (!Number.isFinite(s) || s < 0 || s > 100) e.sugar_pct = 'Porcentaje entre 0 y 100.';
  }
  return e;
}

export function RecipeEditModal({ open, onClose, recipe }: { open: boolean; onClose: () => void; recipe: RecipeDetail }) {
  return (
    <Modal open={open} onClose={onClose} title={`Editar receta ${recipe.code}`}>
      <RecipeEditForm recipe={recipe} onClose={onClose} />
    </Modal>
  );
}

function RecipeEditForm({ recipe, onClose }: { recipe: RecipeDetail; onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<FormState>(() => initial(recipe));
  const [errors, setErrors] = useState<Errors>({});
  const [confirmTwin, setConfirmTwin] = useState(false);
  const [twinError, setTwinError] = useState<string | null>(null);

  const twinChanged = form.speed_ref_twin.trim() !== '' && num(form.speed_ref_twin) !== recipe.speed_ref_twin;

  const mutation = useMutation({
    mutationFn: (body: RecipeUpdate) => updateRecipe(recipe.code, body),
    onSuccess: (saved) => {
      const { message, ...detail } = saved;
      queryClient.setQueryData(['recipes', 'detail', saved.code], detail);
      void queryClient.invalidateQueries({ queryKey: ['recipes', 'list'] });
      toast.success(message || `Receta ${saved.code} actualizada.`);
      onClose();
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
    if (twinChanged && !confirmTwin) {
      setTwinError('Confirme que entiende el efecto del cambio en el OEE del SCADA.');
      focusFirstInvalid(e.currentTarget);
      return;
    }
    setTwinError(null);
    const optional = (v: string) => (v.trim() ? v.trim() : null);
    mutation.mutate({
      name: form.name.trim(),
      route: form.route as RouteCode,
      fill_ml: num(form.fill_ml),
      speed_nominal: num(form.speed_nominal),
      speed_ref_twin: num(form.speed_ref_twin),
      target_units: num(form.target_units),
      units_per_box: num(form.units_per_box),
      flavor: optional(form.flavor),
      presentation: optional(form.presentation),
      fruit: optional(form.fruit),
      sugar_pct: form.sugar_pct.trim() ? num(form.sugar_pct) : null,
      confirm_speed_ref_twin_change: twinChanged && confirmTwin,
    });
  };

  const text = (key: keyof FormState, label: string, extra?: { span?: boolean }) => (
    <Field label={label} name={key} error={errors[key]} className={extra?.span ? 'span-2' : undefined}>
      {(p) => <input {...p} type="text" value={form[key]} onChange={(e) => set(key)(e.target.value)} />}
    </Field>
  );

  const number = (key: keyof FormState, label: string, step: string, hint?: string) => (
    <Field label={label} name={key} error={errors[key]} hint={hint}>
      {(p) => (
        <input
          {...p}
          type="number"
          inputMode="decimal"
          step={step}
          min={0}
          value={form[key]}
          onChange={(e) => set(key)(e.target.value)}
        />
      )}
    </Field>
  );

  return (
    <form onSubmit={onSubmit} noValidate>
      <div className="modal__body">
        <div className="notice">
          <Icon name="info" />
          <span>{recipe.scada_notice}</span>
        </div>
        <div className="form-grid">
          {text('name', 'Nombre', { span: true })}
          <Field label="Ruta" name="route" error={errors.route}>
            {(p) => (
              <select {...p} value={form.route} onChange={(e) => set('route')(e.target.value)}>
                {(Object.keys(ROUTE_LABEL) as RouteCode[]).map((r) => (
                  <option key={r} value={r}>
                    {ROUTE_LABEL[r]}
                  </option>
                ))}
              </select>
            )}
          </Field>
          {number('fill_ml', 'Llenado (ml)', '1')}
          {number('speed_nominal', 'Velocidad nominal (u/min)', '0.1')}
          {number('target_units', 'Meta por lote (u)', '1')}
          {number('units_per_box', 'Unidades por caja', '1')}
          {number('sugar_pct', 'Azúcar (%)', '0.1')}
          {text('flavor', 'Sabor')}
          {text('presentation', 'Presentación')}
          {text('fruit', 'Fruta', { span: true })}
        </div>

        <fieldset className="notice notice--warning">
          <legend className="visually-hidden">Velocidad de referencia del gemelo</legend>
          <Icon name="alert" />
          <div className="stack" style={{ gap: 8, flex: 1, minWidth: 0 }}>
            <strong>Velocidad de referencia del gemelo (speed_ref_twin)</strong>
            <span>
              Es la velocidad calibrada del gemelo digital que el SCADA usa para calcular el rendimiento y el OEE. Valor
              actual: {fmtDec1(recipe.speed_ref_twin)} u/min. No la cambie sin una nueva calibración.
            </span>
            {number('speed_ref_twin', 'Velocidad ref. gemelo (u/min)', '0.1')}
            {twinChanged ? (
              <label className="check check--block">
                <input
                  type="checkbox"
                  name="confirm_speed_ref_twin_change"
                  checked={confirmTwin}
                  onChange={(e) => {
                    setConfirmTwin(e.target.checked);
                    if (e.target.checked) setTwinError(null);
                  }}
                  aria-invalid={twinError ? true : undefined}
                />
                <span>
                  Confirmo el cambio de {fmtDec1(recipe.speed_ref_twin)} a {fmtDec1(num(form.speed_ref_twin))} u/min y
                  entiendo que altera el cálculo del OEE.
                </span>
              </label>
            ) : null}
            {twinError ? (
              <span className="field__error" role="alert">
                {twinError}
              </span>
            ) : null}
          </div>
        </fieldset>
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cancelar
        </button>
        <button type="submit" className="btn btn--primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Guardando…' : 'Guardar receta'}
        </button>
      </div>
    </form>
  );
}
