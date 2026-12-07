import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { errorMessage } from '../api/client';
import {
  changeSalesStatus,
  createCustomer,
  createSalesOrder,
  getErpSummary,
  getSalesOrder,
  listCustomers,
  listItems,
  listSalesOrders,
  updateCustomer,
} from '../api/endpoints';
import type { Customer, CustomerChannel, CustomerIn, SalesOrder, SalesStatus } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { canWriteErp } from '../auth/roles';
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
import { CUSTOMER_CHANNEL, SALES_STATUS, salesStatus } from '../lib/labels';

type Tab = 'pedidos' | 'clientes';

const STATUS_OPTIONS = (Object.keys(SALES_STATUS) as SalesStatus[]).map((s) => ({ value: s, label: SALES_STATUS[s].label }));
const CHANNEL_OPTIONS = (Object.keys(CUSTOMER_CHANNEL) as CustomerChannel[]).map((c) => ({ value: c, label: CUSTOMER_CHANNEL[c] }));

function invalidateErp(queryClient: ReturnType<typeof useQueryClient>) {
  void queryClient.invalidateQueries({ queryKey: ['erp'] });
  void queryClient.invalidateQueries({ queryKey: ['inventory'] });
}

// --------------------------------------------------------------------------- //
// Sales orders
// --------------------------------------------------------------------------- //

function SalesOrderForm({ onClose }: { onClose: (createdId?: number) => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const customers = useQuery({
    queryKey: ['erp', 'customers', 'active'],
    queryFn: ({ signal }) => listCustomers({ active_only: true }, signal),
  });
  const items = useQuery({
    queryKey: ['inventory', 'items', 'finished'],
    queryFn: ({ signal }) => listItems({ category: 'producto_terminado', page_size: 100 }, signal),
    select: (page) => page.items,
  });
  const [customerId, setCustomerId] = useState('');
  const [due, setDue] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<DraftLine[]>([emptyLine()]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [lineErr, setLineErr] = useState<Record<number, string>>({});

  const mutation = useMutation({
    mutationFn: () =>
      createSalesOrder({
        customer_id: Number(customerId),
        due_date: due || null,
        notes: notes.trim() || null,
        lines: lines.map((l) => ({ item_id: Number(l.item_id), quantity: parseNum(l.quantity) ?? 0, unit_price: parseNum(l.value) })),
      }),
    onSuccess: (order) => {
      invalidateErp(queryClient);
      toast.success(`Pedido ${order.code} registrado.`);
      onClose(order.id);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const found: Record<string, string> = {};
    if (!customerId) found.customer = 'Seleccione el cliente.';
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
        <div className="form-grid">
          <Field label="Cliente" name="customer" error={errors.customer}>
            {(p) => (
              <select {...p} value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
                <option value="">{customers.isPending ? 'Cargando…' : 'Seleccione un cliente'}</option>
                {(customers.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {`${c.name} (${CUSTOMER_CHANNEL[c.channel]})`}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field label="Fecha de entrega" name="due">
            {(p) => <input {...p} type="date" value={due} onChange={(e) => setDue(e.target.value)} />}
          </Field>
        </div>
        {items.isPending ? (
          <SkeletonRows rows={3} />
        ) : (
          <LineEditor items={items.data ?? []} lines={lines} onChange={setLines} valueLabel="Precio unitario (COP)" errors={lineErr} showStock />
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
          {mutation.isPending ? 'Guardando…' : 'Registrar pedido'}
        </button>
      </div>
    </form>
  );
}

function SalesOrderDetailView({ orderId, canWrite, onClose }: { orderId: number; canWrite: boolean; onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const detail = useQuery({
    queryKey: ['erp', 'sale', orderId],
    queryFn: ({ signal }) => getSalesOrder(orderId, signal),
  });
  const mutation = useMutation({
    mutationFn: (status: SalesStatus) => changeSalesStatus(orderId, status),
    onSuccess: (order) => {
      invalidateErp(queryClient);
      queryClient.setQueryData(['erp', 'sale', orderId], order);
      toast.success(order.status === 'DISPATCHED' ? `${order.code} despachado; el producto salió del inventario.` : `${order.code}: ${salesStatus(order.status).label}.`);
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
              <LabelBadge value={salesStatus(o.status)} />
            </dd>
          </div>
          <div>
            <dt>Cliente</dt>
            <dd>{o.customer_name}</dd>
          </div>
          <div>
            <dt>Entrega</dt>
            <dd>{o.due_date ? fmtCalendarDate(o.due_date) : '—'}</dd>
          </div>
          <div>
            <dt>Registrado</dt>
            <dd>{fmtDateTime(o.created_at)}</dd>
          </div>
          {o.dispatched_at ? (
            <div>
              <dt>Despachado</dt>
              <dd>{fmtDateTime(o.dispatched_at)}</dd>
            </div>
          ) : null}
          <div>
            <dt>Total</dt>
            <dd>{fmtCop(o.total)}</dd>
          </div>
        </dl>
        <LinesTable lines={o.lines} valueLabel="Precio unitario" showStock={o.status === 'PENDING'} />
        {o.notes ? <p className="muted">{o.notes}</p> : null}
        {o.status === 'PENDING' && o.missing.length ? (
          <div className="notice notice--warning">
            <Icon name="alert" />
            <span>
              <strong>Falta producto terminado:</strong> {o.missing.join('; ')}. Registre el consumo de los lotes terminados (Lotes →
              detalle) para que su producción entre al inventario.
            </span>
          </div>
        ) : null}
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cerrar
        </button>
        {canWrite && o.status === 'PENDING' ? (
          <>
            <button type="button" className="btn btn--danger" onClick={() => mutation.mutate('CANCELLED')} disabled={mutation.isPending}>
              Cancelar pedido
            </button>
            <button type="button" className="btn btn--primary" onClick={() => mutation.mutate('DISPATCHED')} disabled={mutation.isPending || !o.can_dispatch}>
              Despachar
            </button>
          </>
        ) : null}
      </div>
    </>
  );
}

function OrdersTab({ canWrite }: { canWrite: boolean }) {
  const { get, update, page, pageSize } = useUrlState();
  const [creating, setCreating] = useState(false);
  const openId = Number(get('pv')) || null;
  const filters = { status: get('estado'), q: get('q') };
  const query = useQuery({
    queryKey: ['erp', 'sales', filters, page, pageSize],
    queryFn: ({ signal }) => listSalesOrders({ ...filters, page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
  });

  const columns: Column<SalesOrder>[] = [
    {
      key: 'code',
      header: 'Pedido',
      render: (o) => (
        <button type="button" className="link-button code" onClick={() => update({ pv: o.id, page })}>
          {o.code}
        </button>
      ),
    },
    { key: 'customer', header: 'Cliente', render: (o) => <span className="cell-wrap">{o.customer_name}</span> },
    { key: 'status', header: 'Estado', render: (o) => <LabelBadge value={salesStatus(o.status)} /> },
    { key: 'lines', header: 'Productos', align: 'right', render: (o) => fmtInt(o.line_count) },
    { key: 'total', header: 'Total', align: 'right', render: (o) => fmtCop(o.total) },
    { key: 'due', header: 'Entrega', render: (o) => (o.due_date ? fmtCalendarDate(o.due_date) : '—') },
    { key: 'created', header: 'Registrado', render: (o) => <span className="nowrap">{fmtDateTime(o.created_at)}</span> },
  ];

  return (
    <section className="panel" aria-label="Pedidos de venta">
      <div className="filters">
        <SearchInput label="Buscar" value={filters.q} onChange={(q) => update({ q })} placeholder="Código o cliente" />
        <SelectField label="Estado" value={filters.status} options={STATUS_OPTIONS} emptyLabel="Todos" onChange={(estado) => update({ estado })} />
        {canWrite ? (
          <div className="btn-row" style={{ marginLeft: 'auto', alignSelf: 'end' }}>
            <button type="button" className="btn btn--primary" onClick={() => setCreating(true)}>
              <Icon name="plus" />
              Nuevo pedido
            </button>
          </div>
        ) : null}
      </div>
      <DataTable
        caption="Pedidos de venta"
        columns={columns}
        rows={query.data?.items}
        rowKey={(o) => o.id}
        rowAlert={(o) => o.status === 'PENDING' && !!o.due_date && o.due_date < new Date().toISOString().slice(0, 10)}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        emptyTitle="Sin pedidos"
        emptyText={canWrite ? 'Registre el primer pedido con «Nuevo pedido».' : 'El área comercial registra los pedidos.'}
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
      <Modal open={creating} onClose={() => setCreating(false)} title="Nuevo pedido de venta">
        {creating ? (
          <SalesOrderForm
            onClose={(id) => {
              setCreating(false);
              if (id) update({ pv: id });
            }}
          />
        ) : null}
      </Modal>
      <Modal open={openId !== null} onClose={() => update({ pv: null, page })} title="Pedido de venta">
        {openId !== null ? <SalesOrderDetailView orderId={openId} canWrite={canWrite} onClose={() => update({ pv: null, page })} /> : null}
      </Modal>
    </section>
  );
}

// --------------------------------------------------------------------------- //
// Customers
// --------------------------------------------------------------------------- //

function CustomerForm({ customer, onClose }: { customer: Customer | null; onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [data, setData] = useState<CustomerIn>(customer ?? { name: '', tax_id: '', channel: 'supermercado', city: '', contact: '', is_active: true });
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<CustomerIn>) => setData((d) => ({ ...d, ...patch }));
  const clean = (v: string | null) => (v && v.trim() ? v.trim() : null);

  const mutation = useMutation({
    mutationFn: () => {
      const body: CustomerIn = { ...data, name: data.name.trim(), tax_id: clean(data.tax_id), city: clean(data.city), contact: clean(data.contact) };
      return customer ? updateCustomer(customer.id, body) : createCustomer(body);
    },
    onSuccess: (c) => {
      void queryClient.invalidateQueries({ queryKey: ['erp', 'customers'] });
      toast.success(`Cliente ${c.name} guardado.`);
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
          <Field label="Canal" name="channel">
            {(p) => (
              <select {...p} value={data.channel} onChange={(e) => set({ channel: e.target.value as CustomerChannel })}>
                {CHANNEL_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field label="Municipio" name="city">
            {(p) => <input {...p} maxLength={80} value={data.city ?? ''} onChange={(e) => set({ city: e.target.value })} />}
          </Field>
          <Field label="Contacto" name="contact">
            {(p) => <input {...p} maxLength={120} value={data.contact ?? ''} onChange={(e) => set({ contact: e.target.value })} />}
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
          {mutation.isPending ? 'Guardando…' : 'Guardar cliente'}
        </button>
      </div>
    </form>
  );
}

function CustomersTab({ canWrite }: { canWrite: boolean }) {
  const [editing, setEditing] = useState<Customer | 'new' | null>(null);
  const query = useQuery({ queryKey: ['erp', 'customers', 'all'], queryFn: ({ signal }) => listCustomers({}, signal) });
  const columns: Column<Customer>[] = [
    { key: 'name', header: 'Cliente', render: (c) => <span className="cell-wrap">{c.name}</span> },
    { key: 'channel', header: 'Canal', render: (c) => CUSTOMER_CHANNEL[c.channel] },
    { key: 'nit', header: 'NIT', render: (c) => <span className="nowrap">{c.tax_id ?? '—'}</span> },
    { key: 'city', header: 'Municipio', render: (c) => c.city ?? '—' },
    { key: 'contact', header: 'Contacto', render: (c) => c.contact ?? '—' },
    { key: 'active', header: 'Estado', render: (c) => (c.is_active ? 'Activo' : 'Inactivo') },
  ];
  if (canWrite) {
    columns.push({
      key: 'edit',
      header: '',
      headerLabel: 'Acciones',
      align: 'right',
      render: (c) => (
        <button type="button" className="btn btn--small" onClick={() => setEditing(c)}>
          <Icon name="edit" />
          Editar
        </button>
      ),
    });
  }
  return (
    <section className="panel" aria-label="Clientes">
      {canWrite ? (
        <div className="filters">
          <div className="btn-row" style={{ marginLeft: 'auto' }}>
            <button type="button" className="btn btn--primary" onClick={() => setEditing('new')}>
              <Icon name="plus" />
              Nuevo cliente
            </button>
          </div>
        </div>
      ) : null}
      <DataTable
        caption="Clientes"
        columns={columns}
        rows={query.data}
        rowKey={(c) => c.id}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        emptyTitle="Sin clientes"
      />
      <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === 'new' ? 'Nuevo cliente' : 'Editar cliente'}>
        {editing !== null ? <CustomerForm customer={editing === 'new' ? null : editing} onClose={() => setEditing(null)} /> : null}
      </Modal>
    </section>
  );
}

// --------------------------------------------------------------------------- //
// Page
// --------------------------------------------------------------------------- //

export default function SalesPage() {
  const { user } = useAuth();
  const canWrite = canWriteErp(user?.role);
  const { get, update } = useUrlState();
  const tab: Tab = get('vista') === 'clientes' ? 'clientes' : 'pedidos';
  const summary = useQuery({ queryKey: ['erp', 'summary'], queryFn: ({ signal }) => getErpSummary(signal) });
  const finished = useQuery({
    queryKey: ['inventory', 'items', 'finished'],
    queryFn: ({ signal }) => listItems({ category: 'producto_terminado', page_size: 100 }, signal),
    select: (page) => page.items,
  });

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Ventas y despachos</h1>
          <p className="page-header__sub">Pedidos de clientes y salida del producto terminado del inventario.</p>
        </div>
      </div>

      <KpiBand label="Resumen de ventas">
        <Kpi label="Pedidos pendientes" value={summary.data ? fmtInt(summary.data.pending_sales_orders) : '—'} meta="Por despachar" />
        {(finished.data ?? []).map((i) => (
          <Kpi key={i.id} label={i.sku} value={`${fmtQty(i.current_stock)} ${i.uom}`} meta={i.name} to="/inventario" />
        ))}
      </KpiBand>

      <Tabs
        label="Vistas de ventas"
        idPrefix="sales"
        value={tab}
        onChange={(v) => update({ vista: v === 'pedidos' ? null : v, estado: null, q: null, pv: null })}
        tabs={[
          { value: 'pedidos', label: 'Pedidos' },
          { value: 'clientes', label: 'Clientes' },
        ]}
      />
      <div id="sales-panel" role="tabpanel" aria-labelledby={`sales-tab-${tab}`}>
        {tab === 'pedidos' ? <OrdersTab canWrite={canWrite} /> : <CustomersTab canWrite={canWrite} />}
      </div>
    </div>
  );
}
