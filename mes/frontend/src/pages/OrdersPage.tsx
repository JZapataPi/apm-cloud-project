import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { listOrders } from '../api/endpoints';
import type { Order } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { canWriteOrders } from '../auth/roles';
import { Icon } from '../components/Icon';
import { OrderFormModal } from '../components/orders/OrderFormModal';
import { ProgressBar } from '../components/ui/Controls';
import { DataTable, type Column } from '../components/ui/DataTable';
import { DateRange } from '../components/ui/DateRange';
import { Pagination } from '../components/ui/Pagination';
import { SearchInput } from '../components/ui/SearchInput';
import { SelectField } from '../components/ui/SelectField';
import { LabelBadge } from '../components/ui/StatusBadge';
import { useRecipes } from '../hooks/useRecipes';
import { useUrlState } from '../hooks/useUrlState';
import { fmtCalendarDate, fmtInt, fmtPct } from '../lib/format';
import { ORDER_STATUS, ORDER_STATUSES, orderStatus } from '../lib/labels';

const STATUS_OPTIONS = ORDER_STATUSES.map((s) => ({ value: s, label: ORDER_STATUS[s].label }));

const COLUMNS: Column<Order>[] = [
  {
    key: 'code',
    header: 'Orden',
    render: (o) => (
      <Link to={`/ordenes/${o.id}`} className="code">
        {o.code}
      </Link>
    ),
  },
  {
    key: 'recipe',
    header: 'Receta',
    render: (o) => (
      <span>
        <span className="cell-strong">{o.recipe_code}</span> <span className="muted">{o.recipe_name}</span>
      </span>
    ),
  },
  { key: 'target', header: 'Meta (u)', align: 'right', render: (o) => fmtInt(o.target_units) },
  { key: 'produced', header: 'Producido (u)', align: 'right', render: (o) => fmtInt(o.metrics.produced) },
  {
    key: 'compliance',
    header: 'Cumplimiento',
    render: (o) => (
      <div className="progress-cell">
        <span className="tabular text-sm">{fmtPct(o.metrics.compliance_pct)}</span>
        <ProgressBar value={o.metrics.compliance_pct} label={`Cumplimiento de ${o.code}`} />
      </div>
    ),
  },
  { key: 'batches', header: 'Lotes', align: 'right', render: (o) => fmtInt(o.metrics.batch_count) },
  { key: 'priority', header: 'Prioridad', align: 'right', render: (o) => fmtInt(o.priority) },
  { key: 'due', header: 'Compromiso', render: (o) => <span className="nowrap">{fmtCalendarDate(o.due_date)}</span> },
  { key: 'status', header: 'Estado', render: (o) => <LabelBadge value={orderStatus(o.status)} /> },
];

export default function OrdersPage() {
  const { user } = useAuth();
  const canWrite = canWriteOrders(user?.role);
  const { get, update, page, pageSize } = useUrlState();
  const recipes = useRecipes();
  const [creating, setCreating] = useState(false);

  const filters = {
    status: get('status'),
    recipe_code: get('recipe'),
    q: get('q'),
    due_from: get('from'),
    due_to: get('to'),
  };

  const query = useQuery({
    queryKey: ['orders', 'list', filters, page, pageSize],
    queryFn: ({ signal }) => listOrders({ ...filters, page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
  });

  const hasFilters = Object.values(filters).some(Boolean);
  const recipeOptions = (recipes.data ?? []).map((r) => ({ value: r.code, label: `${r.code}: ${r.name ?? ''}` }));

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Órdenes de producción</h1>
          <p className="page-header__sub">
            Planifique la producción y vincule cada orden con los lotes reales que ejecuta el SCADA.
          </p>
        </div>
        {canWrite ? (
          <div className="page-header__actions">
            <button type="button" className="btn btn--primary" onClick={() => setCreating(true)}>
              <Icon name="plus" />
              Nueva orden
            </button>
          </div>
        ) : null}
      </div>

      <section className="panel" aria-label="Listado de órdenes">
        <div className="filters">
          <SearchInput label="Buscar" value={filters.q} onChange={(q) => update({ q })} placeholder="Código OP-2025 o notas…" />
          <SelectField
            label="Estado"
            value={filters.status}
            options={STATUS_OPTIONS}
            emptyLabel="Todos"
            onChange={(status) => update({ status })}
          />
          <SelectField
            label="Receta"
            value={filters.recipe_code}
            options={recipeOptions}
            emptyLabel="Todas"
            onChange={(recipe) => update({ recipe })}
          />
          <DateRange
            from={filters.due_from}
            to={filters.due_to}
            fromLabel="Compromiso desde"
            toLabel="Compromiso hasta"
            onChange={({ from, to }) => update({ from, to })}
          />
          {hasFilters ? (
            <button
              type="button"
              className="btn btn--quiet"
              onClick={() => update({ status: null, recipe: null, q: null, from: null, to: null })}
            >
              Limpiar filtros
            </button>
          ) : null}
        </div>
        <DataTable
          caption="Órdenes de producción"
          columns={COLUMNS}
          rows={query.data?.items}
          rowKey={(o) => o.id}
          isLoading={query.isPending}
          error={query.error}
          onRetry={() => void query.refetch()}
          emptyTitle={hasFilters ? 'Ninguna orden coincide con los filtros' : 'Aún no hay órdenes de producción'}
          emptyText={
            hasFilters
              ? 'Cambie o limpie los filtros para ver más órdenes.'
              : canWrite
                ? 'Cree la primera orden con el botón “Nueva orden”.'
                : 'Un operador o administrador puede crear órdenes.'
          }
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

      <OrderFormModal open={creating} onClose={() => setCreating(false)} />
    </div>
  );
}
