import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { errorMessage } from '../api/client';
import { createQualityCheck, getQualityReference, listBatches, listQualityChecks } from '../api/endpoints';
import type { QualityCheck, QualityRange, QualityReference, QualityResult } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { canWriteQuality } from '../auth/roles';
import { Icon } from '../components/Icon';
import { Field } from '../components/ui/Controls';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Modal } from '../components/ui/Modal';
import { Pagination } from '../components/ui/Pagination';
import { SearchInput } from '../components/ui/SearchInput';
import { SelectField } from '../components/ui/SelectField';
import { LabelBadge } from '../components/ui/StatusBadge';
import { useToast } from '../components/ui/Toast';
import { useUrlState } from '../hooks/useUrlState';
import { fmtDateTime, fmtQty } from '../lib/format';
import { focusFirstInvalid } from '../lib/forms';
import { QUALITY_RESULT, batchStatus, qualityResult } from '../lib/labels';

const DEFAULT_REFERENCE: QualityReference = {
  ph: { min: 4.4, max: 4.6, unit: 'pH' },
  fat_pct: { min: 2.6, max: 3.1, unit: '%' },
  note: 'pH final 4.4–4.6; grasa 2.6–3.1 % según receta.',
};

const RESULT_OPTIONS = (Object.keys(QUALITY_RESULT) as QualityResult[]).map((r) => ({ value: r, label: QUALITY_RESULT[r].label }));

function inRange(value: number | null, range: QualityRange): boolean | null {
  if (value === null) return null;
  return value >= range.min && value <= range.max;
}

function RangeValue({ value, range }: { value: number | null; range: QualityRange }) {
  const ok = inRange(value, range);
  if (ok === null) return <span className="muted">—</span>;
  return (
    <span className={ok ? 'range-ok' : 'range-bad'}>
      {fmtQty(value)}
      <span className="visually-hidden">{ok ? ' (en rango)' : ' (fuera de rango)'}</span>
      {ok ? null : ' ⚠'}
    </span>
  );
}

function num(v: string): number | null {
  if (!v.trim()) return null;
  const n = Number(v.replace(',', '.'));
  return Number.isFinite(n) ? n : Number.NaN;
}

function CheckForm({
  reference,
  initialBatch,
  onClose,
}: {
  reference: QualityReference;
  initialBatch: string;
  onClose: () => void;
}) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [batchId, setBatchId] = useState(initialBatch);
  const [ph, setPh] = useState('');
  const [fat, setFat] = useState('');
  const [temp, setTemp] = useState('');
  const [result, setResult] = useState<'' | QualityResult>('');
  const [notes, setNotes] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});

  const batches = useQuery({
    queryKey: ['batches', 'list', { recent: true }],
    queryFn: ({ signal }) => listBatches({ page_size: 50 }, signal),
    select: (page) => page.items,
  });

  const phN = num(ph);
  const fatN = num(fat);
  const phOk = phN === null || Number.isNaN(phN) ? null : inRange(phN, reference.ph);
  const fatOk = fatN === null || Number.isNaN(fatN) ? null : inRange(fatN, reference.fat_pct);
  const measured = [phOk, fatOk].filter((v): v is boolean => v !== null);
  const suggested: QualityResult | null = measured.length === 0 ? null : measured.every(Boolean) ? 'CONFORME' : 'NO_CONFORME';

  const mutation = useMutation({
    mutationFn: () =>
      createQualityCheck({
        batch_id: batchId,
        ph: phN,
        fat_pct: fatN,
        temperature: num(temp),
        result: result || null,
        notes: notes.trim() || null,
      }),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ['quality'] });
      void queryClient.invalidateQueries({ queryKey: ['batches', 'detail', saved.batch_id] });
      toast.success(`Control registrado para ${saved.batch_id}: ${qualityResult(saved.result).label}.`);
      onClose();
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const found: Record<string, string> = {};
    if (!batchId) found.batch = 'Seleccione el lote.';
    if (phN !== null && (Number.isNaN(phN) || phN < 0 || phN > 14)) found.ph = 'pH entre 0 y 14.';
    if (fatN !== null && (Number.isNaN(fatN) || fatN < 0 || fatN > 100)) found.fat = 'Porcentaje entre 0 y 100.';
    const tN = num(temp);
    if (tN !== null && (Number.isNaN(tN) || tN < -30 || tN > 150)) found.temp = 'Temperatura entre -30 y 150 °C.';
    if (!result && phN === null && fatN === null) found.result = 'Indique el resultado o mida al menos pH o grasa.';
    setErrors(found);
    if (Object.keys(found).length > 0) {
      focusFirstInvalid(e.currentTarget);
      return;
    }
    mutation.mutate();
  };

  const batchOptions = batches.data ?? [];
  const presetMissing = initialBatch !== '' && !batchOptions.some((b) => b.id === initialBatch);

  return (
    <form onSubmit={onSubmit} noValidate>
      <div className="modal__body">
        <Field label="Lote" name="batch_id" error={errors.batch}>
          {(p) => (
            <select {...p} value={batchId} onChange={(e) => setBatchId(e.target.value)} disabled={batches.isPending && !initialBatch}>
              <option value="">{batches.isPending ? 'Cargando lotes…' : 'Seleccione un lote'}</option>
              {presetMissing ? <option value={initialBatch}>{initialBatch}</option> : null}
              {batchOptions.map((b) => (
                <option key={b.id} value={b.id}>
                  {`${b.id}, ${b.recipe ?? ''}, ${batchStatus(b.status).label}, ${fmtDateTime(b.started_at)}`}
                </option>
              ))}
            </select>
          )}
        </Field>
        <div className="form-grid">
          <Field
            label="pH"
            name="ph"
            error={errors.ph}
            hint={`Referencia ${fmtQty(reference.ph.min)} a ${fmtQty(reference.ph.max)}${phOk === false ? ': fuera de rango' : ''}`}
          >
            {(p) => (
              <input {...p} type="number" inputMode="decimal" step="0.01" min={0} max={14} value={ph} onChange={(e) => setPh(e.target.value)} />
            )}
          </Field>
          <Field
            label="Grasa (%)"
            name="fat_pct"
            error={errors.fat}
            hint={`Referencia ${fmtQty(reference.fat_pct.min)} % a ${fmtQty(reference.fat_pct.max)} %${fatOk === false ? ': fuera de rango' : ''}`}
          >
            {(p) => (
              <input {...p} type="number" inputMode="decimal" step="0.01" min={0} max={100} value={fat} onChange={(e) => setFat(e.target.value)} />
            )}
          </Field>
          <Field label="Temperatura (°C)" name="temperature" error={errors.temp}>
            {(p) => (
              <input {...p} type="number" inputMode="decimal" step="0.1" value={temp} onChange={(e) => setTemp(e.target.value)} />
            )}
          </Field>
          <Field
            label="Resultado"
            name="result"
            error={errors.result}
            hint={suggested ? `Sugerido por las mediciones: ${QUALITY_RESULT[suggested].label}` : 'Se sugiere a partir de pH y grasa.'}
          >
            {(p) => (
              <select {...p} value={result} onChange={(e) => setResult(e.target.value as '' | QualityResult)}>
                <option value="">Automático (según referencia)</option>
                {RESULT_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field label="Notas" name="notes" className="span-2">
            {(p) => <textarea {...p} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />}
          </Field>
        </div>
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cancelar
        </button>
        <button type="submit" className="btn btn--primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Guardando…' : 'Registrar control'}
        </button>
      </div>
    </form>
  );
}

export default function QualityPage() {
  const { user } = useAuth();
  const canWrite = canWriteQuality(user?.role);
  const { get, update, page, pageSize } = useUrlState();
  const preset = get('nuevo');
  const [creating, setCreating] = useState(false);
  const modalOpen = canWrite && (creating || preset !== '');

  const reference = useQuery({
    queryKey: ['quality', 'reference'],
    queryFn: ({ signal }) => getQualityReference(signal),
    staleTime: Infinity,
  });
  const ref = reference.data ?? DEFAULT_REFERENCE;

  const filters = { batch_id: get('lote'), result: get('result') };
  const query = useQuery({
    queryKey: ['quality', 'checks', filters, page, pageSize],
    queryFn: ({ signal }) => listQualityChecks({ ...filters, page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
  });

  const closeModal = () => {
    setCreating(false);
    if (preset) update({ nuevo: null });
  };

  const columns: Column<QualityCheck>[] = [
    { key: 'at', header: 'Fecha', render: (q) => <span className="nowrap">{fmtDateTime(q.checked_at)}</span> },
    {
      key: 'batch',
      header: 'Lote',
      render: (q) => (
        <Link to={`/lotes/${encodeURIComponent(q.batch_id)}`} className="code">
          {q.batch_id}
        </Link>
      ),
    },
    { key: 'ph', header: 'pH', align: 'right', render: (q) => <RangeValue value={q.ph} range={ref.ph} /> },
    { key: 'fat', header: 'Grasa (%)', align: 'right', render: (q) => <RangeValue value={q.fat_pct} range={ref.fat_pct} /> },
    { key: 'temp', header: 'Temperatura (°C)', align: 'right', render: (q) => fmtQty(q.temperature) },
    { key: 'result', header: 'Resultado', render: (q) => <LabelBadge value={qualityResult(q.result)} /> },
    { key: 'notes', header: 'Notas', render: (q) => <span className="cell-wrap">{q.notes ?? '—'}</span> },
    { key: 'by', header: 'Registró', render: (q) => q.checked_by ?? '—' },
  ];

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Calidad</h1>
          <p className="page-header__sub">Controles de producto terminado por lote.</p>
        </div>
        {canWrite ? (
          <div className="page-header__actions">
            <button type="button" className="btn btn--primary" onClick={() => setCreating(true)}>
              <Icon name="plus" />
              Registrar control
            </button>
          </div>
        ) : null}
      </div>

      <div className="notice">
        <Icon name="info" />
        <span>
          <strong>Valores de referencia:</strong> pH final {fmtQty(ref.ph.min)} a {fmtQty(ref.ph.max)}; grasa{' '}
          {fmtQty(ref.fat_pct.min)} % a {fmtQty(ref.fat_pct.max)} % según receta. Si no elige el resultado, se marca
          Conforme cuando todas las mediciones están en rango.
        </span>
      </div>

      <section className="panel" aria-label="Controles de calidad">
        <div className="filters">
          <SearchInput label="Lote" value={filters.batch_id} onChange={(lote) => update({ lote })} placeholder="Id exacto, L-2025…" />
          <SelectField label="Resultado" value={filters.result} options={RESULT_OPTIONS} emptyLabel="Todos" onChange={(result) => update({ result })} />
        </div>
        <DataTable
          caption="Controles de calidad"
          columns={columns}
          rows={query.data?.items}
          rowKey={(q) => q.id}
          rowAlert={(q) => q.result === 'NO_CONFORME'}
          isLoading={query.isPending}
          error={query.error}
          onRetry={() => void query.refetch()}
          emptyTitle="Sin controles registrados"
          emptyText={canWrite ? 'Registre el primer control con “Registrar control”.' : 'El equipo de calidad registra los controles por lote.'}
          footer={
            query.data ? (
              <Pagination
                page={page}
                pageSize={pageSize}
                total={query.data.total}
                isFetching={query.isFetching}
                onPageChange={(p) => update({ page: p })}
                onPageSizeChange={(size) => update({ size })}
              />
            ) : null
          }
        />
      </section>

      <Modal open={modalOpen} onClose={closeModal} title="Registrar control de calidad">
        <CheckForm reference={ref} initialBatch={preset} onClose={closeModal} />
      </Modal>
    </div>
  );
}
