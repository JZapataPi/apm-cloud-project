import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { errorMessage } from '../api/client';
import {
  changePurchaseStatus,
  createMilkReception,
  createPurchaseOrder,
  createSupplier,
  getErpSummary,
  getMilkLimits,
  getPurchaseOrder,
  getPurchaseSuggestions,
  listItems,
  listMilkReceptions,
  listPurchaseOrders,
  listSuppliers,
  updateSupplier,
} from '../api/endpoints';
import type {
  MilkLimits,
  MilkReception,
  PurchaseOrder,
  PurchaseStatus,
  Supplier,
  SupplierIn,
  SupplierKind,
} from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { canReceiveMilk, canWriteErp } from '../auth/roles';
import { Icon } from '../components/Icon';
import { LineEditor, LinesTable, emptyLine, lineErrors, parseNum, type DraftLine } from '../components/erp/LineEditor';
import { Field, Tabs } from '../components/ui/Controls';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Kpi, KpiBand } from '../components/ui/Kpi';
import { Modal } from '../components/ui/Modal';
import { Pagination } from '../components/ui/Pagination';
import { SearchInput } from '../components/ui/SearchInput';
import { SelectField } from '../components/ui/SelectField';
import { LabelBadge } from '../components/ui/StatusBadge';
import { ErrorState, SkeletonRows } from '../components/ui/States';
import { useToast } from '../components/ui/Toast';
import { useUrlState } from '../hooks/useUrlState';
import { fmtCalendarDate, fmtCop, fmtDateTime, fmtInt, fmtQty } from '../lib/format';
import { focusFirstInvalid } from '../lib/forms';
import { MILK_RESULT, PURCHASE_ACTION, PURCHASE_STATUS, SUPPLIER_KIND, milkResult, purchaseStatus } from '../lib/labels';

type Tab = 'ordenes' | 'leche' | 'proveedores';

const DEFAULT_LIMITS: MilkLimits = {
  temperature_max: 6,
  acidity_min: 13,
  acidity_max: 17,
  fat_min: 3,
  density_min: 1.03,
  density_max: 1.033,
};

const STATUS_OPTIONS = (Object.keys(PURCHASE_STATUS) as PurchaseStatus[]).map((s) => ({ value: s, label: PURCHASE_STATUS[s].label }));
const KIND_OPTIONS = (Object.keys(SUPPLIER_KIND) as SupplierKind[]).map((k) => ({ value: k, label: SUPPLIER_KIND[k] }));

function invalidateErp(queryClient: ReturnType<typeof useQueryClient>) {
  void queryClient.invalidateQueries({ queryKey: ['erp'] });
  void queryClient.invalidateQueries({ queryKey: ['inventory'] });
}

// --------------------------------------------------------------------------- //
// Purchase orders
// --------------------------------------------------------------------------- //

function PurchaseOrderForm({ fromSuggestion, onClose }: { fromSuggestion: boolean; onClose: (createdId?: number) => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const suppliers = useQuery({
    queryKey: ['erp', 'suppliers', 'active'],
    queryFn: ({ signal }) => listSuppliers({ active_only: true }, signal),
  });
  const items = useQuery({
    queryKey: ['inventory', 'items', 'all'],
    queryFn: ({ signal }) => listItems({ page_size: 100 }, signal),
    select: (page) => page.items.filter((i) => i.category !== 'producto_terminado'),
  });
  const suggestions = useQuery({
    queryKey: ['erp', 'suggestions'],
    queryFn: ({ signal }) => getPurchaseSuggestions(signal),
    enabled: fromSuggestion,
  });

  const [supplierId, setSupplierId] = useState('');
  const [expected, setExpected] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<DraftLine[]>([emptyLine()]);
  const [prefilled, setPrefilled] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [lineErr, setLineErr] = useState<Record<number, string>>({});

  if (fromSuggestion && !prefilled && suggestions.data) {
    const rows = suggestions.data.filter((s) => s.category !== 'producto_terminado');
    setLines(
      rows.length
        ? rows.map((s) => ({ item_id: String(s.item_id), quantity: String(s.suggested_qty), value: s.unit_cost != null ? String(s.unit_cost) : '' }))
        : [emptyLine()],
    );
    setNotes(rows.length ? 'Reposición de ítems bajo el mínimo (sugerencia automática).' : '');
    setPrefilled(true);
  }

  const mutation = useMutation({
    mutationFn: () =>
      createPurchaseOrder({
        supplier_id: Number(supplierId),
        expected_date: expected || null,
        notes: notes.trim() || null,
        lines: lines.map((l) => ({ item_id: Number(l.item_id), quantity: parseNum(l.quantity) ?? 0, unit_cost: parseNum(l.value) })),
      }),
    onSuccess: (order) => {
      invalidateErp(queryClient);
      toast.success(`Orden de compra ${order.code} creada en borrador.`);
      onClose(order.id);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const found: Record<string, string> = {};
    if (!supplierId) found.supplier = 'Seleccione el proveedor.';
    const le = lineErrors(lines);
    setErrors(found);
    setLineErr(le);
    if (Object.keys(found).length || Object.keys(le).length) {
      focusFirstInvalid(e.currentTarget);
      return;
    }
    mutation.mutate();
  };

  return (
    <form onSubmit={onSubmit} noValidate>
      <div className="modal__body">
        {fromSuggestion && prefilled && lines.every((l) => !l.item_id) ? (
          <div className="notice">
            <Icon name="info" />
            <span>No hay materias primas ni empaques bajo el mínimo. Puede armar la orden a mano.</span>
          </div>
        ) : null}
        <div className="form-grid">
          <Field label="Proveedor" name="supplier" error={errors.supplier}>
            {(p) => (
              <select {...p} value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
                <option value="">{suppliers.isPending ? 'Cargando…' : 'Seleccione un proveedor'}</option>
                {(suppliers.data ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {`${s.name} (${SUPPLIER_KIND[s.kind]})`}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field label="Entrega esperada" name="expected">
            {(p) => <input {...p} type="date" value={expected} onChange={(e) => setExpected(e.target.value)} />}
          </Field>
        </div>
        {items.isPending || (fromSuggestion && !prefilled) ? (
          <SkeletonRows rows={3} />
        ) : (
          <LineEditor items={items.data ?? []} lines={lines} onChange={setLines} valueLabel="Costo unitario (COP)" errors={lineErr} />
        )}
        <Field label="Notas" name="notes">
          {(p) => <textarea {...p} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />}
        </Field>
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={() => onClose()} disabled={mutation.isPending}>
          Cancelar
        </button>
        <button type="submit" className="btn btn--primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Guardando…' : 'Crear orden de compra'}
        </button>
      </div>
    </form>
  );
}

function PurchaseOrderDetailView({ orderId, canWrite, onClose }: { orderId: number; canWrite: boolean; onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const detail = useQuery({
    queryKey: ['erp', 'purchase', orderId],
    queryFn: ({ signal }) => getPurchaseOrder(orderId, signal),
  });
  const mutation = useMutation({
    mutationFn: (status: PurchaseStatus) => changePurchaseStatus(orderId, status),
    onSuccess: (order) => {
      invalidateErp(queryClient);
      queryClient.setQueryData(['erp', 'purchase', orderId], order);
      toast.success(
        order.status === 'RECEIVED'
          ? `${order.code} recibida: ${order.lines.length} ítems entraron al inventario.`
          : `${order.code}: ${purchaseStatus(order.status).label}.`,
      );
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  if (detail.isPending) return <div className="modal__body"><SkeletonRows rows={4} /></div>;
  if (detail.error || !detail.data) return <div className="modal__body"><ErrorState error={detail.error} onRetry={() => void detail.refetch()} /></div>;
  const o = detail.data;

  return (
    <>
      <div className="modal__body">
        <dl className="doc-meta">
          <div>
            <dt>Estado</dt>
            <dd>
              <LabelBadge value={purchaseStatus(o.status)} />
            </dd>
          </div>
          <div>
            <dt>Proveedor</dt>
            <dd>{o.supplier_name}</dd>
          </div>
          <div>
            <dt>Entrega esperada</dt>
            <dd>{o.expected_date ? fmtCalendarDate(o.expected_date) : '—'}</dd>
          </div>
          <div>
            <dt>Creada</dt>
            <dd>{fmtDateTime(o.created_at)}</dd>
          </div>
          {o.received_at ? (
            <div>
              <dt>Recibida</dt>
              <dd>{fmtDateTime(o.received_at)}</dd>
            </div>
          ) : null}
          <div>
            <dt>Total</dt>
            <dd>{fmtCop(o.total)}</dd>
          </div>
        </dl>
        <LinesTable lines={o.lines} valueLabel="Costo unitario" />
        {o.notes ? <p className="muted">{o.notes}</p> : null}
        {o.status === 'SENT' ? (
          <div className="notice">
            <Icon name="info" />
            <span>Al recibir la mercancía, cada línea entra al inventario con la referencia {o.code}.</span>
          </div>
        ) : null}
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cerrar
        </button>
        {canWrite
          ? o.allowed_transitions.map((s) => (
              <button
                key={s}
                type="button"
                className={s === 'CANCELLED' ? 'btn btn--danger' : 'btn btn--primary'}
                onClick={() => mutation.mutate(s)}
                disabled={mutation.isPending}
              >
                {PURCHASE_ACTION[s]}
              </button>
            ))
          : null}
      </div>
    </>
  );
}

function OrdersTab({ canWrite }: { canWrite: boolean }) {
  const { get, update, page, pageSize } = useUrlState();
  const [creating, setCreating] = useState<null | 'blank' | 'suggestion'>(null);
  const openId = Number(get('oc')) || null;
  const filters = { status: get('estado'), q: get('q') };
  const query = useQuery({
    queryKey: ['erp', 'purchases', filters, page, pageSize],
    queryFn: ({ signal }) => listPurchaseOrders({ ...filters, page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
  });

  const columns: Column<PurchaseOrder>[] = [
    {
      key: 'code',
      header: 'Orden',
      render: (o) => (
        <button type="button" className="link-button code" onClick={() => update({ oc: o.id, page })}>
          {o.code}
        </button>
      ),
    },
    { key: 'supplier', header: 'Proveedor', render: (o) => <span className="cell-wrap">{o.supplier_name}</span> },
    { key: 'status', header: 'Estado', render: (o) => <LabelBadge value={purchaseStatus(o.status)} /> },
    { key: 'lines', header: 'Ítems', align: 'right', render: (o) => fmtInt(o.line_count) },
    { key: 'total', header: 'Total', align: 'right', render: (o) => fmtCop(o.total) },
    { key: 'expected', header: 'Entrega', render: (o) => (o.expected_date ? fmtCalendarDate(o.expected_date) : '—') },
    { key: 'created', header: 'Creada', render: (o) => <span className="nowrap">{fmtDateTime(o.created_at)}</span> },
  ];

  return (
    <section className="panel" aria-label="Órdenes de compra">
      <div className="filters">
        <SearchInput label="Buscar" value={filters.q} onChange={(q) => update({ q })} placeholder="Código o proveedor" />
        <SelectField label="Estado" value={filters.status} options={STATUS_OPTIONS} emptyLabel="Todos" onChange={(estado) => update({ estado })} />
        {canWrite ? (
          <div className="btn-row" style={{ marginLeft: 'auto', alignSelf: 'end' }}>
            <button type="button" className="btn" onClick={() => setCreating('suggestion')}>
              <Icon name="inventory" />
              Sugerir desde stock bajo
            </button>
            <button type="button" className="btn btn--primary" onClick={() => setCreating('blank')}>
              <Icon name="plus" />
              Nueva orden
            </button>
          </div>
        ) : null}
      </div>
      <DataTable
        caption="Órdenes de compra"
        columns={columns}
        rows={query.data?.items}
        rowKey={(o) => o.id}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        emptyTitle="Sin órdenes de compra"
        emptyText={canWrite ? 'Cree una orden o use «Sugerir desde stock bajo».' : 'El área de compras registra las órdenes.'}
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
      <Modal open={creating !== null} onClose={() => setCreating(null)} title={creating === 'suggestion' ? 'Orden de compra sugerida' : 'Nueva orden de compra'}>
        {creating ? (
          <PurchaseOrderForm
            fromSuggestion={creating === 'suggestion'}
            onClose={(id) => {
              setCreating(null);
              if (id) update({ oc: id });
            }}
          />
        ) : null}
      </Modal>
      <Modal open={openId !== null} onClose={() => update({ oc: null, page })} title="Orden de compra">
        {openId !== null ? <PurchaseOrderDetailView orderId={openId} canWrite={canWrite} onClose={() => update({ oc: null, page })} /> : null}
      </Modal>
    </section>
  );
}

// --------------------------------------------------------------------------- //
// Raw-milk reception
// --------------------------------------------------------------------------- //

function evaluate(limits: MilkLimits, t: number | null, a: number | null, fat: number | null, dens: number | null, antibiotics: boolean): string[] {
  const reasons: string[] = [];
  if (antibiotics) reasons.push('antibióticos positivo');
  if (t !== null && !Number.isNaN(t) && t > limits.temperature_max) reasons.push(`temperatura > ${fmtQty(limits.temperature_max)} °C`);
  if (a !== null && !Number.isNaN(a) && (a < limits.acidity_min || a > limits.acidity_max))
    reasons.push(`acidez fuera de ${fmtQty(limits.acidity_min)}–${fmtQty(limits.acidity_max)} °Th`);
  if (fat !== null && !Number.isNaN(fat) && fat < limits.fat_min) reasons.push(`grasa < ${fmtQty(limits.fat_min)} %`);
  if (dens !== null && !Number.isNaN(dens) && (dens < limits.density_min || dens > limits.density_max))
    reasons.push(`densidad fuera de ${limits.density_min.toFixed(3)}–${limits.density_max.toFixed(3)}`);
  return reasons;
}

function MilkForm({ limits, onClose }: { limits: MilkLimits; onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const suppliers = useQuery({
    queryKey: ['erp', 'suppliers', 'leche'],
    queryFn: ({ signal }) => listSuppliers({ kind: 'leche', active_only: true }, signal),
  });
  const [supplierId, setSupplierId] = useState('');
  const [liters, setLiters] = useState('');
  const [temp, setTemp] = useState('');
  const [acidity, setAcidity] = useState('');
  const [fat, setFat] = useState('');
  const [density, setDensity] = useState('');
  const [antibiotics, setAntibiotics] = useState(false);
  const [notes, setNotes] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});

  const tN = parseNum(temp);
  const aN = parseNum(acidity);
  const fN = parseNum(fat);
  const dN = parseNum(density);
  const reasons = evaluate(limits, tN, aN, fN, dN, antibiotics);
  const ready = tN !== null && aN !== null;

  const mutation = useMutation({
    mutationFn: () =>
      createMilkReception({
        supplier_id: Number(supplierId),
        liters: parseNum(liters) ?? 0,
        temperature: tN ?? 0,
        acidity_th: aN ?? 0,
        fat_pct: fN,
        density: dN,
        antibiotics,
        notes: notes.trim() || null,
      }),
    onSuccess: (r) => {
      invalidateErp(queryClient);
      if (r.result === 'ACEPTADA') toast.success(`${r.code} aceptada: ${fmtQty(r.liters)} L entraron a leche cruda.`);
      else toast.error(`${r.code} rechazada: ${r.reasons ?? ''}.`);
      onClose();
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const found: Record<string, string> = {};
    const lN = parseNum(liters);
    if (!supplierId) found.supplier = 'Seleccione el proveedor.';
    if (lN === null || Number.isNaN(lN) || lN <= 0 || lN > 50000) found.liters = 'Litros entre 1 y 50 000.';
    if (tN === null || Number.isNaN(tN) || tN < -5 || tN > 60) found.temp = 'Temperatura entre -5 y 60 °C.';
    if (aN === null || Number.isNaN(aN) || aN < 0 || aN > 60) found.acidity = 'Acidez entre 0 y 60 °Th.';
    if (fN !== null && (Number.isNaN(fN) || fN < 0 || fN > 15)) found.fat = 'Grasa entre 0 y 15 %.';
    if (dN !== null && (Number.isNaN(dN) || dN < 1 || dN > 1.1)) found.density = 'Densidad entre 1,000 y 1,100 g/mL.';
    setErrors(found);
    if (Object.keys(found).length) {
      focusFirstInvalid(e.currentTarget);
      return;
    }
    mutation.mutate();
  };

  return (
    <form onSubmit={onSubmit} noValidate>
      <div className="modal__body">
        <div className="form-grid">
          <Field label="Proveedor de leche" name="supplier" error={errors.supplier}>
            {(p) => (
              <select {...p} value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
                <option value="">{suppliers.isPending ? 'Cargando…' : 'Seleccione un proveedor'}</option>
                {(suppliers.data ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field label="Litros recibidos" name="liters" error={errors.liters}>
            {(p) => <input {...p} type="number" inputMode="decimal" min={0} step="any" value={liters} onChange={(e) => setLiters(e.target.value)} />}
          </Field>
          <Field label="Temperatura (°C)" name="temperature" error={errors.temp} hint={`Máximo ${fmtQty(limits.temperature_max)} °C`}>
            {(p) => <input {...p} type="number" inputMode="decimal" step="0.1" value={temp} onChange={(e) => setTemp(e.target.value)} />}
          </Field>
          <Field label="Acidez (°Th)" name="acidity" error={errors.acidity} hint={`${fmtQty(limits.acidity_min)} a ${fmtQty(limits.acidity_max)} °Th`}>
            {(p) => <input {...p} type="number" inputMode="decimal" step="0.1" value={acidity} onChange={(e) => setAcidity(e.target.value)} />}
          </Field>
          <Field label="Grasa (%)" name="fat" error={errors.fat} hint={`Mínimo ${fmtQty(limits.fat_min)} % (opcional)`}>
            {(p) => <input {...p} type="number" inputMode="decimal" step="0.01" value={fat} onChange={(e) => setFat(e.target.value)} />}
          </Field>
          <Field label="Densidad (g/mL)" name="density" error={errors.density} hint={`${limits.density_min.toFixed(3)} a ${limits.density_max.toFixed(3)} (opcional)`}>
            {(p) => <input {...p} type="number" inputMode="decimal" step="0.001" value={density} onChange={(e) => setDensity(e.target.value)} />}
          </Field>
          <div className="field span-2">
            <label className="milk-check">
              <input type="checkbox" checked={antibiotics} onChange={(e) => setAntibiotics(e.target.checked)} />
              Prueba de antibióticos positiva
            </label>
          </div>
          <Field label="Notas" name="notes" className="span-2">
            {(p) => <textarea {...p} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />}
          </Field>
        </div>
        {ready || antibiotics ? (
          reasons.length ? (
            <div className="notice notice--danger" role="status">
              <Icon name="alert" />
              <span>
                <strong>Se rechazará:</strong> {reasons.join('; ')}. No entra al inventario.
              </span>
            </div>
          ) : (
            <div className="notice" role="status">
              <Icon name="info" />
              <span>
                <strong>Cumple los criterios.</strong> Al registrarla, los litros entran a leche cruda (MP-LECHE).
              </span>
            </div>
          )
        ) : null}
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cancelar
        </button>
        <button type="submit" className="btn btn--primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Guardando…' : 'Registrar recepción'}
        </button>
      </div>
    </form>
  );
}

function MilkTab({ canWrite }: { canWrite: boolean }) {
  const { get, update, page, pageSize } = useUrlState();
  const [creating, setCreating] = useState(false);
  const limitsQuery = useQuery({ queryKey: ['erp', 'milk-limits'], queryFn: ({ signal }) => getMilkLimits(signal), staleTime: Infinity });
  const limits = limitsQuery.data ?? DEFAULT_LIMITS;
  const filters = { result: get('resultado') };
  const query = useQuery({
    queryKey: ['erp', 'milk', filters, page, pageSize],
    queryFn: ({ signal }) => listMilkReceptions({ ...filters, page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
  });
  const resultOptions = (Object.keys(MILK_RESULT) as (keyof typeof MILK_RESULT)[]).map((r) => ({ value: r, label: MILK_RESULT[r].label }));

  const columns: Column<MilkReception>[] = [
    { key: 'code', header: 'Recepción', render: (r) => <span className="code nowrap">{r.code}</span> },
    { key: 'at', header: 'Fecha', render: (r) => <span className="nowrap">{fmtDateTime(r.received_at)}</span> },
    { key: 'supplier', header: 'Proveedor', render: (r) => <span className="cell-wrap">{r.supplier_name}</span> },
    { key: 'liters', header: 'Litros', align: 'right', render: (r) => fmtQty(r.liters) },
    { key: 'temp', header: '°C', align: 'right', render: (r) => fmtQty(r.temperature) },
    { key: 'acid', header: '°Th', align: 'right', render: (r) => fmtQty(r.acidity_th) },
    { key: 'fat', header: 'Grasa %', align: 'right', render: (r) => fmtQty(r.fat_pct) },
    { key: 'ab', header: 'Antibióticos', render: (r) => (r.antibiotics ? 'Positivo' : 'Negativo') },
    { key: 'result', header: 'Resultado', render: (r) => <LabelBadge value={milkResult(r.result)} /> },
    { key: 'reasons', header: 'Motivo', render: (r) => <span className="cell-wrap">{r.reasons ?? '—'}</span> },
  ];

  return (
    <section className="panel" aria-label="Recepción de leche cruda">
      <div className="notice">
        <Icon name="info" />
        <span>
          <strong>Criterios de aceptación (Decreto 616 de 2006):</strong> temperatura hasta {fmtQty(limits.temperature_max)} °C, acidez{' '}
          {fmtQty(limits.acidity_min)}–{fmtQty(limits.acidity_max)} °Th, grasa mínima {fmtQty(limits.fat_min)} %, densidad{' '}
          {limits.density_min.toFixed(3)}–{limits.density_max.toFixed(3)} g/mL y antibióticos negativos. La leche aceptada entra al
          inventario; la rechazada queda registrada con su motivo.
        </span>
      </div>
      <div className="filters">
        <SelectField label="Resultado" value={filters.result} options={resultOptions} emptyLabel="Todos" onChange={(resultado) => update({ resultado })} />
        {canWrite ? (
          <div className="btn-row" style={{ marginLeft: 'auto', alignSelf: 'end' }}>
            <button type="button" className="btn btn--primary" onClick={() => setCreating(true)}>
              <Icon name="plus" />
              Registrar recepción
            </button>
          </div>
        ) : null}
      </div>
      <DataTable
        caption="Recepciones de leche"
        columns={columns}
        rows={query.data?.items}
        rowKey={(r) => r.id}
        rowAlert={(r) => r.result === 'RECHAZADA'}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        emptyTitle="Sin recepciones de leche"
        emptyText="Cada cantina que llega a la plataforma se registra aquí con sus pruebas."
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
      <Modal open={creating} onClose={() => setCreating(false)} title="Registrar recepción de leche">
        {creating ? <MilkForm limits={limits} onClose={() => setCreating(false)} /> : null}
      </Modal>
    </section>
  );
}

// --------------------------------------------------------------------------- //
// Suppliers
// --------------------------------------------------------------------------- //

function SupplierForm({ supplier, onClose }: { supplier: Supplier | null; onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [data, setData] = useState<SupplierIn>(
    supplier ?? { name: '', tax_id: '', kind: 'leche', contact: '', phone: '', city: '', is_active: true },
  );
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<SupplierIn>) => setData((d) => ({ ...d, ...patch }));
  const clean = (v: string | null) => (v && v.trim() ? v.trim() : null);

  const mutation = useMutation({
    mutationFn: () => {
      const body: SupplierIn = { ...data, name: data.name.trim(), tax_id: clean(data.tax_id), contact: clean(data.contact), phone: clean(data.phone), city: clean(data.city) };
      return supplier ? updateSupplier(supplier.id, body) : createSupplier(body);
    },
    onSuccess: (s) => {
      void queryClient.invalidateQueries({ queryKey: ['erp', 'suppliers'] });
      toast.success(`Proveedor ${s.name} guardado.`);
      onClose();
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!data.name.trim()) {
      setError('Escriba el nombre.');
      focusFirstInvalid(e.currentTarget);
      return;
    }
    mutation.mutate();
  };

  return (
    <form onSubmit={onSubmit} noValidate>
      <div className="modal__body">
        <div className="form-grid">
          <Field label="Nombre o razón social" name="name" error={error} className="span-2">
            {(p) => <input {...p} maxLength={200} value={data.name} onChange={(e) => set({ name: e.target.value })} />}
          </Field>
          <Field label="NIT" name="tax_id">
            {(p) => <input {...p} maxLength={40} value={data.tax_id ?? ''} onChange={(e) => set({ tax_id: e.target.value })} />}
          </Field>
          <Field label="Tipo" name="kind">
            {(p) => (
              <select {...p} value={data.kind} onChange={(e) => set({ kind: e.target.value as SupplierKind })}>
                {KIND_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field label="Contacto" name="contact">
            {(p) => <input {...p} maxLength={120} value={data.contact ?? ''} onChange={(e) => set({ contact: e.target.value })} />}
          </Field>
          <Field label="Teléfono" name="phone">
            {(p) => <input {...p} maxLength={40} value={data.phone ?? ''} onChange={(e) => set({ phone: e.target.value })} />}
          </Field>
          <Field label="Municipio" name="city">
            {(p) => <input {...p} maxLength={80} value={data.city ?? ''} onChange={(e) => set({ city: e.target.value })} />}
          </Field>
          <div className="field">
            <label className="milk-check">
              <input type="checkbox" checked={data.is_active} onChange={(e) => set({ is_active: e.target.checked })} />
              Activo
            </label>
          </div>
        </div>
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cancelar
        </button>
        <button type="submit" className="btn btn--primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Guardando…' : 'Guardar proveedor'}
        </button>
      </div>
    </form>
  );
}

function SuppliersTab({ canWrite }: { canWrite: boolean }) {
  const [editing, setEditing] = useState<Supplier | 'new' | null>(null);
  const query = useQuery({ queryKey: ['erp', 'suppliers', 'all'], queryFn: ({ signal }) => listSuppliers({}, signal) });
  const columns: Column<Supplier>[] = [
    { key: 'name', header: 'Proveedor', render: (s) => <span className="cell-wrap">{s.name}</span> },
    { key: 'kind', header: 'Tipo', render: (s) => SUPPLIER_KIND[s.kind] },
    { key: 'nit', header: 'NIT', render: (s) => <span className="nowrap">{s.tax_id ?? '—'}</span> },
    { key: 'contact', header: 'Contacto', render: (s) => s.contact ?? '—' },
    { key: 'phone', header: 'Teléfono', render: (s) => <span className="nowrap">{s.phone ?? '—'}</span> },
    { key: 'city', header: 'Municipio', render: (s) => s.city ?? '—' },
    { key: 'active', header: 'Estado', render: (s) => (s.is_active ? 'Activo' : 'Inactivo') },
  ];
  if (canWrite) {
    columns.push({
      key: 'edit',
      header: '',
      headerLabel: 'Acciones',
      align: 'right',
      render: (s) => (
        <button type="button" className="btn btn--small" onClick={() => setEditing(s)}>
          <Icon name="edit" />
          Editar
        </button>
      ),
    });
  }
  return (
    <section className="panel" aria-label="Proveedores">
      {canWrite ? (
        <div className="filters">
          <div className="btn-row" style={{ marginLeft: 'auto' }}>
            <button type="button" className="btn btn--primary" onClick={() => setEditing('new')}>
              <Icon name="plus" />
              Nuevo proveedor
            </button>
          </div>
        </div>
      ) : null}
      <DataTable
        caption="Proveedores"
        columns={columns}
        rows={query.data}
        rowKey={(s) => s.id}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        emptyTitle="Sin proveedores"
      />
      <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === 'new' ? 'Nuevo proveedor' : 'Editar proveedor'}>
        {editing !== null ? <SupplierForm supplier={editing === 'new' ? null : editing} onClose={() => setEditing(null)} /> : null}
      </Modal>
    </section>
  );
}

// --------------------------------------------------------------------------- //
// Page
// --------------------------------------------------------------------------- //

export default function PurchasingPage() {
  const { user } = useAuth();
  const canWrite = canWriteErp(user?.role);
  const canMilk = canReceiveMilk(user?.role);
  const { get, update } = useUrlState();
  const raw = get('vista', 'ordenes');
  const tab: Tab = raw === 'leche' || raw === 'proveedores' ? raw : 'ordenes';
  const summary = useQuery({ queryKey: ['erp', 'summary'], queryFn: ({ signal }) => getErpSummary(signal) });
  const s = summary.data;

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Compras y recepción de leche</h1>
          <p className="page-header__sub">Proveedores, órdenes de compra y control de la leche cruda que llega a la plataforma.</p>
        </div>
      </div>

      <KpiBand label="Resumen de compras">
        <Kpi label="Órdenes abiertas" value={s ? fmtInt(s.open_purchase_orders) : '—'} meta="Borrador o enviadas" />
        <Kpi label="Leche aceptada, 7 días" value={s ? `${fmtQty(s.milk_liters_7d)} L` : '—'} meta="Entró al inventario" />
        <Kpi label="Recepciones rechazadas" value={s ? fmtInt(s.milk_rejected_7d) : '—'} meta="Últimos 7 días" alert={!!s && s.milk_rejected_7d > 0} />
        <Kpi label="Ítems bajo mínimo" value={s ? fmtInt(s.low_stock_items) : '—'} meta="Ver inventario" alert={!!s && s.low_stock_items > 0} to="/inventario" />
      </KpiBand>

      <Tabs
        label="Vistas de compras"
        idPrefix="purchasing"
        value={tab}
        onChange={(v) => update({ vista: v === 'ordenes' ? null : v, estado: null, q: null, resultado: null, oc: null })}
        tabs={[
          { value: 'ordenes', label: 'Órdenes de compra' },
          { value: 'leche', label: 'Recepción de leche' },
          { value: 'proveedores', label: 'Proveedores' },
        ]}
      />
      <div id="purchasing-panel" role="tabpanel" aria-labelledby={`purchasing-tab-${tab}`}>
        {tab === 'ordenes' ? <OrdersTab canWrite={canWrite} /> : null}
        {tab === 'leche' ? <MilkTab canWrite={canMilk} /> : null}
        {tab === 'proveedores' ? <SuppliersTab canWrite={canWrite} /> : null}
      </div>
    </div>
  );
}
