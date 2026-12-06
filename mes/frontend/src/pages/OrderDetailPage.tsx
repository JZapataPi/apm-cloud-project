import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useId, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { errorMessage } from '../api/client';
import { changeOrderStatus, deleteOrder, getOrder, linkBatch, listBatches, unlinkBatch } from '../api/endpoints';
import type { OrderBatch, OrderDetail, OrderStatus } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { canWriteOrders } from '../auth/roles';
import { Icon } from '../components/Icon';
import { OrderFormModal } from '../components/orders/OrderFormModal';
import { Panel, ProgressBar } from '../components/ui/Controls';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Kpi, KpiBand } from '../components/ui/Kpi';
import { LabelBadge } from '../components/ui/StatusBadge';
import { EmptyState, ErrorState, PageLoading } from '../components/ui/States';
import { useToast } from '../components/ui/Toast';
import { fmtCalendarDate, fmtDateTime, fmtInt, fmtPct } from '../lib/format';
import { ORDER_STATUS, ORDER_TRANSITION_ACTION, batchStatus, orderStatus, routeLabel } from '../lib/labels';

const LINKABLE: OrderStatus[] = ['RELEASED', 'IN_PROGRESS'];
const FINAL: OrderStatus[] = ['COMPLETED', 'CANCELLED'];

function LinkBatchForm({ order }: { order: OrderDetail }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const selectId = useId();
  const [batchId, setBatchId] = useState('');

  const candidates = useQuery({
    queryKey: ['batches', 'list', { recipe: order.recipe_code, unlinked: true }],
    queryFn: ({ signal }) => listBatches({ recipe: order.recipe_code, page_size: 100 }, signal),
    select: (page) => page.items.filter((b) => b.order_id === null),
  });

  const mutation = useMutation({
    mutationFn: (id: string) => linkBatch(order.id, id),
    onSuccess: (saved, id) => {
      queryClient.setQueryData(['orders', 'detail', saved.id], saved);
      void queryClient.invalidateQueries({ queryKey: ['orders'] });
      void queryClient.invalidateQueries({ queryKey: ['batches'] });
      toast.success(`Lote ${id} vinculado a ${saved.code}.`);
      setBatchId('');
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (batchId) mutation.mutate(batchId);
  };

  const options = candidates.data ?? [];

  return (
    <form className="filters" onSubmit={onSubmit} style={{ borderBottom: 0, borderTop: '1px solid var(--line)' }}>
      <div className="field field--grow">
        <label htmlFor={selectId}>Vincular lote de {order.recipe_code}</label>
        <select
          id={selectId}
          value={batchId}
          onChange={(e) => setBatchId(e.target.value)}
          disabled={candidates.isPending || options.length === 0}
        >
          <option value="">
            {candidates.isPending
              ? 'Cargando lotes…'
              : options.length === 0
                ? 'No hay lotes libres de esta receta'
                : 'Seleccione un lote sin orden'}
          </option>
          {options.map((b) => (
            <option key={b.id} value={b.id}>
              {`${b.id}, ${batchStatus(b.status).label}, ${fmtInt(b.units_produced)} u, ${fmtDateTime(b.started_at)}`}
            </option>
          ))}
        </select>
      </div>
      <button type="submit" className="btn btn--primary" disabled={!batchId || mutation.isPending}>
        <Icon name="link" />
        {mutation.isPending ? 'Vinculando…' : 'Vincular lote'}
      </button>
    </form>
  );
}

export default function OrderDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const validId = Number.isInteger(id) && id > 0;
  const { user } = useAuth();
  const canWrite = canWriteOrders(user?.role);
  const toast = useToast();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const [editing, setEditing] = useState(false);
  const [confirmStatus, setConfirmStatus] = useState<'COMPLETED' | 'CANCELLED' | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [unlinkTarget, setUnlinkTarget] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ['orders', 'detail', id],
    queryFn: ({ signal }) => getOrder(id, signal),
    enabled: validId,
  });

  const onSaved = (saved: OrderDetail) => {
    queryClient.setQueryData(['orders', 'detail', saved.id], saved);
    void queryClient.invalidateQueries({ queryKey: ['orders', 'list'] });
    void queryClient.invalidateQueries({ queryKey: ['batches'] });
  };

  const statusMutation = useMutation({
    mutationFn: (status: OrderStatus) => changeOrderStatus(id, status),
    onSuccess: (saved) => {
      onSaved(saved);
      setConfirmStatus(null);
      toast.success(`Orden ${saved.code}: ${ORDER_STATUS[saved.status].label.toLowerCase()}.`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const unlinkMutation = useMutation({
    mutationFn: (batchId: string) => unlinkBatch(id, batchId),
    onSuccess: (saved, batchId) => {
      onSaved(saved);
      setUnlinkTarget(null);
      toast.success(`Lote ${batchId} desvinculado.`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteOrder(id),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: ['orders', 'detail', id] });
      void queryClient.invalidateQueries({ queryKey: ['orders', 'list'] });
      toast.success('Orden eliminada.');
      navigate('/ordenes', { replace: true });
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  if (!validId) {
    return (
      <div className="page">
        <div className="panel">
          <EmptyState title="Orden no válida" action={<Link to="/ordenes">Volver a órdenes</Link>} />
        </div>
      </div>
    );
  }
  if (query.isPending) return <PageLoading />;
  if (query.isError || !query.data) {
    return (
      <div className="page">
        <div className="panel">
          <ErrorState error={query.error} onRetry={() => void query.refetch()} title="No se pudo cargar la orden" />
        </div>
      </div>
    );
  }

  const order = query.data;
  const m = order.metrics;
  const isFinal = FINAL.includes(order.status);
  const transitions = order.allowed_transitions;

  const batchColumns: Column<OrderBatch>[] = [
    {
      key: 'id',
      header: 'Lote',
      render: (b) => (
        <Link to={`/lotes/${encodeURIComponent(b.id)}`} className="code">
          {b.id}
        </Link>
      ),
    },
    { key: 'route', header: 'Ruta', render: (b) => routeLabel(b.route) },
    { key: 'start', header: 'Inicio', render: (b) => <span className="nowrap">{fmtDateTime(b.started_at)}</span> },
    { key: 'end', header: 'Fin', render: (b) => <span className="nowrap">{fmtDateTime(b.ended_at)}</span> },
    { key: 'produced', header: 'Producido (u)', align: 'right', render: (b) => fmtInt(b.units_produced) },
    { key: 'packaged', header: 'Empacado (u)', align: 'right', render: (b) => fmtInt(b.units_packaged) },
    { key: 'oee', header: 'OEE', align: 'right', render: (b) => fmtPct(b.oee) },
    { key: 'status', header: 'Estado', render: (b) => <LabelBadge value={batchStatus(b.status)} /> },
  ];
  if (canWrite && !isFinal) {
    batchColumns.push({
      key: 'actions',
      header: <span className="visually-hidden">Acciones</span>,
      align: 'right',
      render: (b) => (
        <div className="row-actions">
          <button
            type="button"
            className="btn btn--small"
            onClick={() => setUnlinkTarget(b.id)}
            aria-label={`Desvincular lote ${b.id}`}
          >
            <Icon name="unlink" />
            Desvincular
          </button>
        </div>
      ),
    });
  }

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <nav className="breadcrumb" aria-label="Ruta de navegación">
            <Link to="/ordenes">Órdenes de producción</Link> / {order.code}
          </nav>
          <div className="inline">
            <h1 className="code">{order.code}</h1>
            <LabelBadge value={orderStatus(order.status)} />
          </div>
          <p className="page-header__sub">
            {order.recipe_code} {order.recipe_name ? `(${order.recipe_name})` : ''}, meta {fmtInt(order.target_units)} u
          </p>
        </div>
        {canWrite ? (
          <div className="page-header__actions">
            {transitions
              .filter((t) => t !== 'CANCELLED')
              .map((t) => (
                <button
                  key={t}
                  type="button"
                  className="btn btn--primary"
                  disabled={statusMutation.isPending}
                  onClick={() => (t === 'COMPLETED' ? setConfirmStatus('COMPLETED') : statusMutation.mutate(t))}
                >
                  {ORDER_TRANSITION_ACTION[t]}
                </button>
              ))}
            <button type="button" className="btn" onClick={() => setEditing(true)}>
              <Icon name="edit" />
              Editar
            </button>
            {transitions.includes('CANCELLED') ? (
              <button type="button" className="btn" onClick={() => setConfirmStatus('CANCELLED')}>
                {ORDER_TRANSITION_ACTION.CANCELLED}
              </button>
            ) : null}
            {order.status === 'DRAFT' || order.status === 'CANCELLED' ? (
              <button type="button" className="btn" onClick={() => setConfirmDelete(true)}>
                <Icon name="trash" />
                Eliminar
              </button>
            ) : null}
          </div>
        ) : null}
      </div>

      <KpiBand label="Planificado frente a real">
        <Kpi label="Meta" value={fmtInt(order.target_units)} meta="unidades planificadas" />
        <Kpi label="Producido" value={fmtInt(m.produced)} meta={`${fmtInt(m.batch_count)} lotes vinculados`} />
        <Kpi label="Empacado" value={fmtInt(m.packaged)} meta="unidades" />
        <Kpi
          label="Cumplimiento"
          value={fmtPct(m.compliance_pct)}
          meta={<ProgressBar value={m.compliance_pct} label="Cumplimiento de la orden" />}
        />
        <Kpi label="Merma" value={fmtInt(m.waste_units)} meta={`${fmtPct(m.waste_pct)} de lo producido`} />
      </KpiBand>

      <Panel title="Datos de la orden">
        <dl className="facts">
          <div>
            <dt>Receta</dt>
            <dd>
              <Link to={`/recetas/${encodeURIComponent(order.recipe_code)}`}>{order.recipe_code}</Link>{' '}
              {order.recipe_name}
            </dd>
          </div>
          <div>
            <dt>Prioridad</dt>
            <dd>{fmtInt(order.priority)}</dd>
          </div>
          <div>
            <dt>Fecha compromiso</dt>
            <dd>{fmtCalendarDate(order.due_date)}</dd>
          </div>
          <div>
            <dt>Creada</dt>
            <dd>{fmtDateTime(order.created_at)}</dd>
          </div>
          <div>
            <dt>Iniciada</dt>
            <dd>{fmtDateTime(order.started_at)}</dd>
          </div>
          <div>
            <dt>Completada</dt>
            <dd>{fmtDateTime(order.completed_at)}</dd>
          </div>
          <div>
            <dt>Creada por</dt>
            <dd>{order.created_by ?? '—'}</dd>
          </div>
          <div style={{ gridColumn: '1 / -1' }}>
            <dt>Notas</dt>
            <dd style={{ whiteSpace: 'pre-wrap' }}>{order.notes || 'Sin notas'}</dd>
          </div>
        </dl>
      </Panel>

      <Panel
        title="Lotes vinculados"
        description="Lotes reales del SCADA que cuentan para esta orden. Un lote solo puede pertenecer a una orden."
        flush
      >
        <DataTable
          caption="Lotes vinculados a la orden"
          columns={batchColumns}
          rows={order.batches}
          rowKey={(b) => b.id}
          emptyTitle="Sin lotes vinculados"
          emptyText={
            LINKABLE.includes(order.status)
              ? 'Vincule los lotes de la misma receta que produjo el SCADA para esta orden.'
              : order.status === 'DRAFT'
                ? 'Libere la orden para poder vincular lotes.'
                : 'La orden ya no admite lotes nuevos.'
          }
        />
        {canWrite && LINKABLE.includes(order.status) ? <LinkBatchForm order={order} /> : null}
      </Panel>

      <OrderFormModal open={editing} onClose={() => setEditing(false)} order={order} />

      <ConfirmDialog
        open={confirmStatus !== null}
        title={confirmStatus === 'COMPLETED' ? `Completar ${order.code}` : `Cancelar ${order.code}`}
        confirmLabel={confirmStatus === 'COMPLETED' ? 'Completar orden' : 'Cancelar orden'}
        danger={confirmStatus === 'CANCELLED'}
        pending={statusMutation.isPending}
        onConfirm={() => {
          if (confirmStatus) statusMutation.mutate(confirmStatus);
        }}
        onCancel={() => setConfirmStatus(null)}
      >
        {confirmStatus === 'COMPLETED' ? (
          <p>
            La orden pasará a Completada con {fmtInt(m.produced)} de {fmtInt(order.target_units)} u producidas (
            {fmtPct(m.compliance_pct)}). Después no se podrán vincular más lotes.
          </p>
        ) : (
          <p>La orden pasará a Cancelada y no podrá reactivarse. Los lotes vinculados se conservan como referencia.</p>
        )}
      </ConfirmDialog>

      <ConfirmDialog
        open={confirmDelete}
        title={`Eliminar ${order.code}`}
        confirmLabel="Eliminar orden"
        danger
        pending={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
        onCancel={() => setConfirmDelete(false)}
      >
        <p>Se eliminará la orden y sus vínculos con lotes. Los lotes del SCADA no se modifican.</p>
      </ConfirmDialog>

      <ConfirmDialog
        open={unlinkTarget !== null}
        title="Desvincular lote"
        confirmLabel="Desvincular"
        pending={unlinkMutation.isPending}
        onConfirm={() => {
          if (unlinkTarget) unlinkMutation.mutate(unlinkTarget);
        }}
        onCancel={() => setUnlinkTarget(null)}
      >
        <p>
          El lote <strong className="code">{unlinkTarget}</strong> dejará de contar para {order.code}. Podrá vincularlo
          de nuevo o asignarlo a otra orden.
        </p>
      </ConfirmDialog>
    </div>
  );
}
