import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useId, useMemo, useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { errorMessage } from '../api/client';
import { assignBatchToOrder, consumeBatch, getBatch, listOrders } from '../api/endpoints';
import type { Alarm, BatchDetail, ConsumptionLine, QualityCheck } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { canWriteInventory, canWriteOrders, canWriteQuality } from '../auth/roles';
import { OeeChart } from '../components/charts/Charts';
import { Icon } from '../components/Icon';
import { Panel, ProgressBar } from '../components/ui/Controls';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Kpi, KpiBand } from '../components/ui/Kpi';
import { LabelBadge, StatusBadge } from '../components/ui/StatusBadge';
import { EmptyState, ErrorState, PageLoading } from '../components/ui/States';
import { useToast } from '../components/ui/Toast';
import { fmtCop, fmtDateTime, fmtDec1, fmtDuration, fmtInt, fmtPct, fmtQty, fmtTime } from '../lib/format';
import { batchStatus, categoryLabel, orderStatus, qualityResult, routeLabel, severity } from '../lib/labels';

const ALARM_COLUMNS: Column<Alarm>[] = [
  { key: 'ts', header: 'Fecha', render: (a) => <span className="nowrap">{fmtDateTime(a.ts)}</span> },
  { key: 'severity', header: 'Severidad', render: (a) => <LabelBadge value={severity(a.severity)} /> },
  { key: 'code', header: 'Código', render: (a) => <span className="code">{a.code}</span> },
  { key: 'message', header: 'Mensaje', render: (a) => <span className="cell-wrap">{a.message ?? '—'}</span> },
  {
    key: 'cleared',
    header: 'Despejada',
    render: (a) => (a.cleared_at ? <span className="nowrap">{fmtDateTime(a.cleared_at)}</span> : <StatusBadge tone="danger" label="Activa" />),
  },
];

const QUALITY_COLUMNS: Column<QualityCheck>[] = [
  { key: 'at', header: 'Fecha', render: (q) => <span className="nowrap">{fmtDateTime(q.checked_at)}</span> },
  { key: 'ph', header: 'pH', align: 'right', render: (q) => fmtQty(q.ph) },
  { key: 'fat', header: 'Grasa (%)', align: 'right', render: (q) => fmtQty(q.fat_pct) },
  { key: 'temp', header: 'Temperatura (°C)', align: 'right', render: (q) => fmtQty(q.temperature) },
  { key: 'result', header: 'Resultado', render: (q) => <LabelBadge value={qualityResult(q.result)} /> },
  { key: 'by', header: 'Registró', render: (q) => q.checked_by ?? '—' },
];

const CONSUMPTION_COLUMNS: Column<ConsumptionLine>[] = [
  {
    key: 'item',
    header: 'Ítem',
    render: (l) => (
      <span>
        <span className="cell-strong">{l.name}</span> <span className="muted code">{l.sku}</span>
      </span>
    ),
  },
  { key: 'cat', header: 'Categoría', render: (l) => categoryLabel(l.category) },
  { key: 'std', header: 'Lote estándar', align: 'right', render: (l) => `${fmtQty(l.qty_per_batch)} ${l.uom}` },
  { key: 'theo', header: 'Consumo teórico', align: 'right', render: (l) => <strong>{`${fmtQty(l.theoretical_qty)} ${l.uom}`}</strong> },
  { key: 'stock', header: 'Stock actual', align: 'right', render: (l) => `${fmtQty(l.current_stock)} ${l.uom}` },
  {
    key: 'state',
    header: 'Disponibilidad',
    render: (l) =>
      l.current_stock !== null && l.current_stock < l.theoretical_qty ? (
        <StatusBadge tone="warning" label="Stock insuficiente" />
      ) : (
        <StatusBadge tone="info" label="Suficiente" />
      ),
  },
  {
    key: 'cost',
    header: 'Costo teórico',
    align: 'right',
    render: (l) => fmtCop(l.unit_cost !== null ? l.unit_cost * l.theoretical_qty : null),
  },
];

function AssignOrderForm({ batch }: { batch: BatchDetail }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const selectId = useId();
  const [orderId, setOrderId] = useState('');

  const orders = useQuery({
    queryKey: ['orders', 'list', { recipe_code: batch.recipe, linkable: true }],
    queryFn: ({ signal }) => listOrders({ recipe_code: batch.recipe, page_size: 100 }, signal),
    enabled: Boolean(batch.recipe),
    select: (page) => page.items.filter((o) => o.status === 'RELEASED' || o.status === 'IN_PROGRESS'),
  });

  const mutation = useMutation({
    mutationFn: (id: number) => assignBatchToOrder(batch.id, id),
    onSuccess: (saved) => {
      queryClient.setQueryData(['batches', 'detail', saved.id], saved);
      void queryClient.invalidateQueries({ queryKey: ['orders'] });
      void queryClient.invalidateQueries({ queryKey: ['batches', 'list'] });
      toast.success(`Lote asignado a la orden ${saved.order?.code ?? ''}.`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (orderId) mutation.mutate(Number(orderId));
  };

  const options = orders.data ?? [];

  return (
    <form className="inline" onSubmit={onSubmit} style={{ alignItems: 'flex-end' }}>
      <div className="field" style={{ minWidth: 260, flex: 1 }}>
        <label htmlFor={selectId}>Asignar a una orden de {batch.recipe}</label>
        <select
          id={selectId}
          value={orderId}
          onChange={(e) => setOrderId(e.target.value)}
          disabled={orders.isPending || options.length === 0}
        >
          <option value="">
            {orders.isPending
              ? 'Cargando órdenes…'
              : options.length === 0
                ? 'No hay órdenes liberadas o en proceso de esta receta'
                : 'Seleccione una orden'}
          </option>
          {options.map((o) => (
            <option key={o.id} value={o.id}>
              {`${o.code}, ${orderStatus(o.status).label}, meta ${fmtInt(o.target_units)} u`}
            </option>
          ))}
        </select>
      </div>
      <button type="submit" className="btn btn--primary" disabled={!orderId || mutation.isPending}>
        <Icon name="link" />
        {mutation.isPending ? 'Asignando…' : 'Asignar'}
      </button>
    </form>
  );
}

export default function BatchDetailPage() {
  const { id = '' } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [confirmConsume, setConfirmConsume] = useState(false);

  const query = useQuery({
    queryKey: ['batches', 'detail', id],
    queryFn: ({ signal }) => getBatch(id, signal),
    enabled: id !== '',
    refetchInterval: (q) => (q.state.data?.status === 'RUNNING' ? 30_000 : false),
  });

  const consume = useMutation({
    mutationFn: () => consumeBatch(id),
    onSuccess: (res) => {
      setConfirmConsume(false);
      void queryClient.invalidateQueries({ queryKey: ['batches', 'detail', id] });
      void queryClient.invalidateQueries({ queryKey: ['inventory'] });
      toast.success(`Consumo registrado: ${fmtInt(res.movements.length)} salidas de inventario con referencia ${res.batch_id}.`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const samples = query.data?.oee_samples;
  const oeePoints = useMemo(
    () =>
      (samples ?? []).map((s) => ({
        t: s.ts,
        availability: s.availability,
        performance: s.performance,
        quality: s.quality,
        oee: s.oee,
      })),
    [samples],
  );

  if (query.isPending) return <PageLoading />;
  if (query.isError || !query.data) {
    return (
      <div className="page">
        <div className="panel">
          <ErrorState error={query.error} onRetry={() => void query.refetch()} title="No se pudo cargar el lote" />
        </div>
      </div>
    );
  }

  const b = query.data;
  const role = user?.role;
  const running = b.status === 'RUNNING';
  const c = b.consumption;
  const canConsume = canWriteInventory(role) && !c.registered && !running && c.lines.length > 0;

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <nav className="breadcrumb" aria-label="Ruta de navegación">
            <Link to="/lotes">Lotes</Link> / {b.id}
          </nav>
          <div className="inline">
            <h1 className="code">{b.id}</h1>
            <LabelBadge value={batchStatus(b.status)} />
          </div>
          <p className="page-header__sub">
            {b.recipe_name ?? b.recipe} en {routeLabel(b.route)}, iniciado {fmtDateTime(b.started_at)}
          </p>
        </div>
      </div>

      <KpiBand label="Resultados del lote">
        <Kpi
          label="Producido"
          value={
            <>
              {fmtInt(b.units_produced)} <small>/ {fmtInt(b.target_units)}</small>
            </>
          }
          meta={<ProgressBar value={b.progress_pct} label="Avance del lote" accent={running} />}
        />
        <Kpi label="Empacado" value={fmtInt(b.units_packaged)} meta="unidades" />
        <Kpi
          label="OEE"
          value={fmtPct(b.oee)}
          meta={`D ${fmtPct(b.availability)}, R ${fmtPct(b.performance)}, C ${fmtPct(b.quality)}`}
        />
        <Kpi label="Tasa" value={fmtDec1(b.rate_u_min)} meta="unidades por minuto" />
        <Kpi label="Duración" value={fmtDuration(b.started_at, b.ended_at)} meta={running ? 'en curso' : `fin ${fmtTime(b.ended_at)}`} />
      </KpiBand>

      <div className="grid-2">
        <Panel title="Datos del lote">
          <dl className="facts">
            <div>
              <dt>Receta</dt>
              <dd>
                {b.recipe ? <Link to={`/recetas/${encodeURIComponent(b.recipe)}`}>{b.recipe}</Link> : '—'} {b.recipe_name}
              </dd>
            </div>
            <div>
              <dt>Ruta</dt>
              <dd>{routeLabel(b.route)}</dd>
            </div>
            <div>
              <dt>Inicio</dt>
              <dd>{fmtDateTime(b.started_at)}</dd>
            </div>
            <div>
              <dt>Fin</dt>
              <dd>{running ? 'En curso' : fmtDateTime(b.ended_at)}</dd>
            </div>
            <div>
              <dt>Meta</dt>
              <dd>{fmtInt(b.target_units)} u</dd>
            </div>
            <div>
              <dt>Merma</dt>
              <dd>
                {b.units_produced !== null && b.units_packaged !== null
                  ? `${fmtInt(b.units_produced - b.units_packaged)} u`
                  : '—'}
              </dd>
            </div>
          </dl>
        </Panel>
        <Panel title="Orden de producción">
          {b.order ? (
            <div className="stack">
              <div className="inline">
                <Link to={`/ordenes/${b.order.id}`} className="cell-strong code">
                  {b.order.code}
                </Link>
                <LabelBadge value={orderStatus(b.order.status)} />
              </div>
              <p className="muted text-sm">Este lote cuenta para el cumplimiento de la orden. Para cambiarlo, desvincúlelo desde la orden.</p>
            </div>
          ) : canWriteOrders(role) ? (
            <AssignOrderForm batch={b} />
          ) : (
            <p className="muted">Lote sin orden asignada.</p>
          )}
        </Panel>
      </div>

      <Panel title="Evolución del OEE" description="OEE acumulado del lote, muestreado por el SCADA cada 30 s mientras está en curso.">
        {oeePoints.length > 0 ? (
          <OeeChart data={oeePoints} tickFormatter={fmtTime} />
        ) : (
          <EmptyState title="Sin muestras de OEE para este lote" />
        )}
      </Panel>

      <Panel
        title="Alarmas durante el lote"
        description="Alarmas del SCADA cuya hora cae entre el inicio y el fin del lote."
        flush
      >
        <DataTable
          caption="Alarmas durante el lote"
          columns={ALARM_COLUMNS}
          rows={b.alarms}
          rowKey={(a) => a.id}
          emptyTitle="Sin alarmas en la ventana del lote"
        />
      </Panel>

      <Panel
        title="Controles de calidad"
        flush
        actions={
          canWriteQuality(role) ? (
            <Link className="btn btn--small" to={`/calidad?nuevo=${encodeURIComponent(b.id)}`}>
              <Icon name="plus" />
              Registrar control
            </Link>
          ) : undefined
        }
      >
        <DataTable
          caption="Controles de calidad del lote"
          columns={QUALITY_COLUMNS}
          rows={b.quality_checks}
          rowKey={(q) => q.id}
          emptyTitle="Sin controles de calidad"
          emptyText="Referencia: pH final 4,4 a 4,6; grasa 2,6 % a 3,1 %."
        />
      </Panel>

      <Panel
        title="Consumo teórico de materiales"
        description={`Lista de materiales de la receta escalada por producido / meta (factor ${fmtQty(c.factor)}).`}
        flush
        actions={
          c.registered ? (
            <StatusBadge tone="info" label="Consumo registrado en inventario" />
          ) : canConsume ? (
            <button type="button" className="btn btn--small btn--primary" onClick={() => setConfirmConsume(true)}>
              <Icon name="movement" />
              Registrar consumo
            </button>
          ) : running ? (
            <span className="muted text-sm">Podrá registrar el consumo cuando el lote termine.</span>
          ) : undefined
        }
      >
        <DataTable
          caption="Consumo teórico del lote"
          columns={CONSUMPTION_COLUMNS}
          rows={c.lines}
          rowKey={(l) => l.item_id}
          rowAlert={(l) => l.current_stock !== null && l.current_stock < l.theoretical_qty}
          emptyTitle="La receta no tiene lista de materiales"
          emptyText="Los componentes por receta se siembran al iniciar el backend del MES."
        />
      </Panel>

      <ConfirmDialog
        open={confirmConsume}
        title="Registrar consumo del lote"
        confirmLabel="Registrar salidas"
        pending={consume.isPending}
        onConfirm={() => consume.mutate()}
        onCancel={() => setConfirmConsume(false)}
      >
        <p>
          Se crearán {fmtInt(c.lines.length)} salidas de inventario con referencia <strong className="code">{b.id}</strong>,
          una por material, con las cantidades teóricas. Solo se puede registrar una vez por lote.
        </p>
      </ConfirmDialog>
    </div>
  );
}
