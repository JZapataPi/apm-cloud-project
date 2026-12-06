import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { listBatches } from '../api/endpoints';
import type { Batch } from '../api/types';
import { DataTable, type Column } from '../components/ui/DataTable';
import { DateRange } from '../components/ui/DateRange';
import { Pagination } from '../components/ui/Pagination';
import { SearchInput } from '../components/ui/SearchInput';
import { SelectField } from '../components/ui/SelectField';
import { LabelBadge } from '../components/ui/StatusBadge';
import { useRecipes } from '../hooks/useRecipes';
import { useUrlState } from '../hooks/useUrlState';
import { fmtDateTime, fmtInt, fmtPct } from '../lib/format';
import { BATCH_STATUS, ROUTE_LABEL, batchStatus, routeLabel } from '../lib/labels';

const STATUS_OPTIONS = (Object.keys(BATCH_STATUS) as (keyof typeof BATCH_STATUS)[]).map((s) => ({
  value: s,
  label: BATCH_STATUS[s].label,
}));

const ROUTE_OPTIONS = (Object.keys(ROUTE_LABEL) as (keyof typeof ROUTE_LABEL)[]).map((r) => ({
  value: r,
  label: ROUTE_LABEL[r],
}));

const COLUMNS: Column<Batch>[] = [
  {
    key: 'id',
    header: 'Lote',
    render: (b) => (
      <Link to={`/lotes/${encodeURIComponent(b.id)}`} className="code">
        {b.id}
      </Link>
    ),
  },
  {
    key: 'recipe',
    header: 'Receta',
    render: (b) => (
      <span>
        <span className="cell-strong">{b.recipe}</span> <span className="muted">{b.recipe_name}</span>
      </span>
    ),
  },
  { key: 'route', header: 'Ruta', render: (b) => <span className="nowrap">{routeLabel(b.route)}</span> },
  { key: 'start', header: 'Inicio', render: (b) => <span className="nowrap">{fmtDateTime(b.started_at)}</span> },
  { key: 'end', header: 'Fin', render: (b) => <span className="nowrap">{fmtDateTime(b.ended_at)}</span> },
  { key: 'target', header: 'Meta (u)', align: 'right', render: (b) => fmtInt(b.target_units) },
  { key: 'produced', header: 'Producido (u)', align: 'right', render: (b) => fmtInt(b.units_produced) },
  { key: 'packaged', header: 'Empacado (u)', align: 'right', render: (b) => fmtInt(b.units_packaged) },
  { key: 'oee', header: 'OEE', align: 'right', render: (b) => fmtPct(b.oee) },
  {
    key: 'order',
    header: 'Orden',
    render: (b) =>
      b.order_id ? (
        <Link to={`/ordenes/${b.order_id}`} className="code">
          {b.order_code}
        </Link>
      ) : (
        <span className="muted">Sin orden</span>
      ),
  },
  { key: 'status', header: 'Estado', render: (b) => <LabelBadge value={batchStatus(b.status)} /> },
];

export default function BatchesPage() {
  const { get, update, page, pageSize } = useUrlState();
  const recipes = useRecipes();

  const filters = {
    status: get('status'),
    recipe: get('recipe'),
    route: get('route'),
    from: get('from'),
    to: get('to'),
    q: get('q'),
  };

  const query = useQuery({
    queryKey: ['batches', 'list', filters, page, pageSize],
    queryFn: ({ signal }) => listBatches({ ...filters, page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
    refetchInterval: 30_000,
  });

  const hasFilters = Object.values(filters).some(Boolean);
  const recipeOptions = (recipes.data ?? []).map((r) => ({ value: r.code, label: `${r.code}: ${r.name ?? ''}` }));

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Lotes</h1>
          <p className="page-header__sub">
            Lotes registrados por el SCADA. Abra un lote para ver su OEE, alarmas, calidad y consumo teórico.
          </p>
        </div>
      </div>

      <section className="panel" aria-label="Listado de lotes">
        <div className="filters">
          <SearchInput label="Buscar lote" value={filters.q} onChange={(q) => update({ q })} placeholder="L-2025…" />
          <SelectField label="Estado" value={filters.status} options={STATUS_OPTIONS} emptyLabel="Todos" onChange={(status) => update({ status })} />
          <SelectField label="Receta" value={filters.recipe} options={recipeOptions} emptyLabel="Todas" onChange={(recipe) => update({ recipe })} />
          <SelectField label="Ruta" value={filters.route} options={ROUTE_OPTIONS} emptyLabel="Todas" onChange={(route) => update({ route })} />
          <DateRange from={filters.from} to={filters.to} fromLabel="Inicio desde" toLabel="Inicio hasta" onChange={(r) => update(r)} />
          {hasFilters ? (
            <button
              type="button"
              className="btn btn--quiet"
              onClick={() => update({ status: null, recipe: null, route: null, from: null, to: null, q: null })}
            >
              Limpiar filtros
            </button>
          ) : null}
        </div>
        <DataTable
          caption="Lotes del SCADA"
          columns={COLUMNS}
          rows={query.data?.items}
          rowKey={(b) => b.id}
          isLoading={query.isPending}
          error={query.error}
          onRetry={() => void query.refetch()}
          emptyTitle={hasFilters ? 'Ningún lote coincide con los filtros' : 'El SCADA aún no ha registrado lotes'}
          emptyText={hasFilters ? 'Cambie o limpie los filtros.' : 'Los lotes aparecen cuando la línea arranca desde el SCADA.'}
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
    </div>
  );
}
