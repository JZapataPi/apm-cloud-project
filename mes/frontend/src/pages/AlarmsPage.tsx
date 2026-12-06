import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { listAlarms } from '../api/endpoints';
import type { Alarm, Severity } from '../api/types';
import { Icon } from '../components/Icon';
import { DataTable, type Column } from '../components/ui/DataTable';
import { DateRange } from '../components/ui/DateRange';
import { Pagination } from '../components/ui/Pagination';
import { SelectField } from '../components/ui/SelectField';
import { LabelBadge, StatusBadge } from '../components/ui/StatusBadge';
import { useUrlState } from '../hooks/useUrlState';
import { fmtDateTime, fmtDateTimeSec } from '../lib/format';
import { SEVERITY, severity } from '../lib/labels';
import { LIVE_REFETCH_MS } from '../lib/queryClient';
import { SCADA_URL } from '../lib/config';

const SEVERITY_OPTIONS = (Object.keys(SEVERITY) as Severity[]).map((s) => ({ value: s, label: SEVERITY[s].label }));
const ACTIVE_OPTIONS = [
  { value: 'true', label: 'Activas' },
  { value: 'false', label: 'Despejadas' },
];
const ACKED_OPTIONS = [
  { value: 'true', label: 'Reconocidas' },
  { value: 'false', label: 'Sin reconocer' },
];

const COLUMNS: Column<Alarm>[] = [
  { key: 'ts', header: 'Fecha', render: (a) => <span className="nowrap">{fmtDateTimeSec(a.ts)}</span> },
  { key: 'severity', header: 'Severidad', render: (a) => <LabelBadge value={severity(a.severity)} /> },
  { key: 'code', header: 'Código', render: (a) => <span className="code cell-strong">{a.code}</span> },
  { key: 'message', header: 'Mensaje', render: (a) => <span className="cell-wrap">{a.message ?? '—'}</span> },
  {
    key: 'state',
    header: 'Estado',
    render: (a) => (a.active ? <StatusBadge tone="danger" label="Activa" /> : <StatusBadge tone="neutral" label="Despejada" />),
  },
  {
    key: 'acked',
    header: 'Reconocida',
    render: (a) =>
      a.acked_at ? <span className="nowrap">{fmtDateTime(a.acked_at)}</span> : <span className="muted">Pendiente</span>,
  },
  {
    key: 'cleared',
    header: 'Despejada',
    render: (a) => (a.cleared_at ? <span className="nowrap">{fmtDateTime(a.cleared_at)}</span> : <span className="muted">—</span>),
  },
];

export default function AlarmsPage() {
  const { get, update, page, pageSize } = useUrlState();
  const filters = {
    severity: get('severity'),
    active: get('active'),
    acked: get('acked'),
    from: get('from'),
    to: get('to'),
  };

  const query = useQuery({
    queryKey: ['alarms', filters, page, pageSize],
    queryFn: ({ signal }) => listAlarms({ ...filters, page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
    refetchInterval: LIVE_REFETCH_MS,
  });

  const hasFilters = Object.values(filters).some(Boolean);

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Alarmas</h1>
          <p className="page-header__sub">Alarmas activas e históricas registradas por el SCADA. Se actualiza cada 15 s.</p>
        </div>
      </div>

      <div className="notice">
        <Icon name="info" />
        <span>
          <strong>Vista de solo lectura.</strong> Las alarmas se reconocen en el SCADA (
          <a href={SCADA_URL} target="_blank" rel="noreferrer">
            Node-RED
          </a>
          ), que actualiza su estado cada pocos segundos; un reconocimiento hecho desde el MES se perdería.
        </span>
      </div>

      <section className="panel" aria-label="Listado de alarmas">
        <div className="filters">
          <SelectField label="Severidad" value={filters.severity} options={SEVERITY_OPTIONS} emptyLabel="Todas" onChange={(v) => update({ severity: v })} />
          <SelectField label="Estado" value={filters.active} options={ACTIVE_OPTIONS} emptyLabel="Todas" onChange={(v) => update({ active: v })} />
          <SelectField label="Reconocimiento" value={filters.acked} options={ACKED_OPTIONS} emptyLabel="Todas" onChange={(v) => update({ acked: v })} />
          <DateRange from={filters.from} to={filters.to} onChange={(r) => update(r)} />
          {hasFilters ? (
            <button
              type="button"
              className="btn btn--quiet"
              onClick={() => update({ severity: null, active: null, acked: null, from: null, to: null })}
            >
              Limpiar filtros
            </button>
          ) : null}
        </div>
        <DataTable
          caption="Alarmas del SCADA"
          columns={COLUMNS}
          rows={query.data?.items}
          rowKey={(a) => a.id}
          rowAlert={(a) => a.active}
          isLoading={query.isPending}
          error={query.error}
          onRetry={() => void query.refetch()}
          emptyTitle={hasFilters ? 'Ninguna alarma coincide con los filtros' : 'Sin alarmas registradas'}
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
