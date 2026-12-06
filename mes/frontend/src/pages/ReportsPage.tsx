import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import { getOeeReport, getOrdersReport, getProductionReport } from '../api/endpoints';
import type { OeeReportRow, OrdersReportRow, ProductionReportRow } from '../api/types';
import { CategoryBarChart } from '../components/charts/Charts';
import { Panel, ProgressBar, Segmented } from '../components/ui/Controls';
import { DataTable, type Column } from '../components/ui/DataTable';
import { DateRange } from '../components/ui/DateRange';
import { ExportCsvButton } from '../components/ui/ExportCsvButton';
import { SelectField } from '../components/ui/SelectField';
import { LabelBadge, StatusBadge } from '../components/ui/StatusBadge';
import { useUrlState } from '../hooks/useUrlState';
import { addDays, fmtCalendarDate, fmtDateTime, fmtDec1, fmtInt, fmtPct, todayPlant } from '../lib/format';
import { ORDER_STATUS, ORDER_STATUSES, orderStatus } from '../lib/labels';
import { chartColors } from '../lib/palette';

type OeeGroup = 'day' | 'week' | 'recipe';
type ProductionGroup = 'day' | 'recipe';

const OEE_GROUPS: { value: OeeGroup; label: string }[] = [
  { value: 'day', label: 'Día' },
  { value: 'week', label: 'Semana' },
  { value: 'recipe', label: 'Receta' },
];
const PRODUCTION_GROUPS: { value: ProductionGroup; label: string }[] = [
  { value: 'day', label: 'Día' },
  { value: 'recipe', label: 'Receta' },
];
const STATUS_OPTIONS = ORDER_STATUSES.map((s) => ({ value: s, label: ORDER_STATUS[s].label }));

const OEE_SERIES = [{ key: 'oee', name: 'OEE', color: chartColors.blue }];
const PRODUCTION_SERIES = [
  { key: 'units_produced', name: 'Producido', color: chartColors.blue },
  { key: 'units_packaged', name: 'Empacado', color: chartColors.accent },
];

function periodLabel(row: { period: string | null; recipe: string | null; recipe_name: string | null }, group: string, short = false): string {
  if (group === 'recipe') return row.recipe_name ? `${row.recipe} ${row.recipe_name}` : row.recipe ?? 'Sin receta';
  const day = fmtCalendarDate(row.period, short);
  return group === 'week' ? `Semana del ${day}` : day;
}

function periodHeader(group: string): string {
  if (group === 'recipe') return 'Receta';
  return group === 'week' ? 'Semana' : 'Día';
}

function oeeColumns(group: OeeGroup): Column<OeeReportRow>[] {
  return [
    { key: 'period', header: periodHeader(group), render: (r) => <span className="cell-strong">{periodLabel(r, group)}</span> },
    { key: 'batches', header: 'Lotes', align: 'right', render: (r) => fmtInt(r.batches) },
    { key: 'a', header: 'Disponibilidad', align: 'right', render: (r) => fmtPct(r.availability) },
    { key: 'p', header: 'Rendimiento', align: 'right', render: (r) => fmtPct(r.performance) },
    { key: 'q', header: 'Calidad', align: 'right', render: (r) => fmtPct(r.quality) },
    { key: 'oee', header: 'OEE', align: 'right', render: (r) => <strong>{fmtPct(r.oee)}</strong> },
    { key: 'range', header: 'Mín. / máx.', align: 'right', render: (r) => `${fmtPct(r.oee_min)} / ${fmtPct(r.oee_max)}` },
    { key: 'rate', header: 'Tasa (u/min)', align: 'right', render: (r) => fmtDec1(r.rate_u_min) },
  ];
}

function productionColumns(group: ProductionGroup): Column<ProductionReportRow>[] {
  return [
    { key: 'period', header: periodHeader(group), render: (r) => <span className="cell-strong">{periodLabel(r, group)}</span> },
    { key: 'batches', header: 'Lotes', align: 'right', render: (r) => fmtInt(r.batches) },
    { key: 'target', header: 'Meta (u)', align: 'right', render: (r) => fmtInt(r.target_units) },
    { key: 'produced', header: 'Producido (u)', align: 'right', render: (r) => fmtInt(r.units_produced) },
    { key: 'packaged', header: 'Empacado (u)', align: 'right', render: (r) => fmtInt(r.units_packaged) },
    { key: 'waste', header: 'Merma (u)', align: 'right', render: (r) => fmtInt(r.waste_units) },
    { key: 'waste_pct', header: 'Merma (%)', align: 'right', render: (r) => fmtPct(r.waste_pct) },
  ];
}

const ORDER_COLUMNS: Column<OrdersReportRow>[] = [
  {
    key: 'code',
    header: 'Orden',
    render: (r) => (
      <Link to={`/ordenes/${r.id}`} className="code">
        {r.code}
      </Link>
    ),
  },
  { key: 'recipe', header: 'Receta', render: (r) => r.recipe_code },
  { key: 'status', header: 'Estado', render: (r) => <LabelBadge value={orderStatus(r.status)} /> },
  { key: 'target', header: 'Meta (u)', align: 'right', render: (r) => fmtInt(r.target_units) },
  { key: 'produced', header: 'Producido (u)', align: 'right', render: (r) => fmtInt(r.produced) },
  {
    key: 'compliance',
    header: 'Cumplimiento',
    render: (r) => (
      <div className="progress-cell">
        <span className="tabular text-sm">{fmtPct(r.compliance_pct)}</span>
        <ProgressBar value={r.compliance_pct} label={`Cumplimiento de ${r.code}`} />
      </div>
    ),
  },
  { key: 'waste', header: 'Merma (%)', align: 'right', render: (r) => fmtPct(r.waste_pct) },
  { key: 'due', header: 'Compromiso', render: (r) => <span className="nowrap">{fmtCalendarDate(r.due_date)}</span> },
  { key: 'done', header: 'Completada', render: (r) => <span className="nowrap">{fmtDateTime(r.completed_at)}</span> },
  {
    key: 'on_time',
    header: 'A tiempo',
    render: (r) =>
      r.on_time === null ? (
        <span className="muted">—</span>
      ) : r.on_time ? (
        <StatusBadge tone="info" label="Sí" />
      ) : (
        <StatusBadge tone="warning" label="No" />
      ),
  },
];

export default function ReportsPage() {
  const { get, update } = useUrlState();
  const today = todayPlant();
  const from = get('from', addDays(today, -29));
  const to = get('to', today);
  const oeeGroupRaw = get('oee', 'day');
  const oeeGroup: OeeGroup = oeeGroupRaw === 'week' || oeeGroupRaw === 'recipe' ? oeeGroupRaw : 'day';
  const productionGroup: ProductionGroup = get('prod', 'day') === 'recipe' ? 'recipe' : 'day';
  const orderStatusFilter = get('status');
  const range = { from, to };

  const oee = useQuery({
    queryKey: ['reports', 'oee', range, oeeGroup],
    queryFn: ({ signal }) => getOeeReport({ ...range, group: oeeGroup }, signal),
    placeholderData: keepPreviousData,
  });
  const production = useQuery({
    queryKey: ['reports', 'production', range, productionGroup],
    queryFn: ({ signal }) => getProductionReport({ ...range, group: productionGroup }, signal),
    placeholderData: keepPreviousData,
  });
  const orders = useQuery({
    queryKey: ['reports', 'orders', range, orderStatusFilter],
    queryFn: ({ signal }) => getOrdersReport({ ...range, status: orderStatusFilter }, signal),
    placeholderData: keepPreviousData,
  });

  const oeeRows = oee.data?.rows;
  const oeeChart = useMemo(
    () => (oeeRows ?? []).map((r) => ({ label: periodLabel(r, oeeGroup, true), oee: r.oee })),
    [oeeRows, oeeGroup],
  );
  const productionRows = production.data?.rows;
  const productionChart = useMemo(
    () =>
      (productionRows ?? []).map((r) => ({
        label: periodLabel(r, productionGroup, true),
        units_produced: r.units_produced,
        units_packaged: r.units_packaged,
      })),
    [productionRows, productionGroup],
  );

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Reportes</h1>
          <p className="page-header__sub">
            Días y semanas en hora de Bogotá. El OEE de cada lote es su último valor acumulado registrado por el SCADA.
          </p>
        </div>
        <div className="page-header__actions" style={{ alignItems: 'flex-end' }}>
          <DateRange
            from={from}
            to={to}
            onChange={(r) => update({ from: r.from || null, to: r.to || null })}
          />
        </div>
      </div>

      <Panel
        title="OEE"
        description="Promedio del OEE final de los lotes iniciados en el rango."
        actions={
          <>
            <Segmented label="Agrupar OEE por" options={OEE_GROUPS} value={oeeGroup} onChange={(v) => update({ oee: v === 'day' ? null : v })} />
            <ExportCsvButton path="/api/reports/oee" query={{ ...range, group: oeeGroup }} fallbackName={`reporte_oee_${oeeGroup}.csv`} />
          </>
        }
        flush
      >
        {oeeChart.length > 0 ? (
          <div style={{ padding: '16px 20px 0' }}>
            <CategoryBarChart
              data={oeeChart}
              categoryKey="label"
              series={OEE_SERIES}
              valueFormatter={fmtPct}
              domainMax={100}
              height={220}
            />
          </div>
        ) : null}
        <DataTable
          caption="Reporte de OEE"
          columns={oeeColumns(oeeGroup)}
          rows={oeeRows}
          rowKey={(r) => `${r.period ?? ''}-${r.recipe ?? ''}`}
          isLoading={oee.isPending}
          error={oee.error}
          onRetry={() => void oee.refetch()}
          emptyTitle="Sin lotes con OEE en el rango"
        />
      </Panel>

      <Panel
        title="Producción"
        description="Meta, producido, empacado y merma de los lotes iniciados en el rango."
        actions={
          <>
            <Segmented
              label="Agrupar producción por"
              options={PRODUCTION_GROUPS}
              value={productionGroup}
              onChange={(v) => update({ prod: v === 'day' ? null : v })}
            />
            <ExportCsvButton
              path="/api/reports/production"
              query={{ ...range, group: productionGroup }}
              fallbackName={`reporte_produccion_${productionGroup}.csv`}
            />
          </>
        }
        flush
      >
        {productionChart.length > 0 ? (
          <div style={{ padding: '16px 20px 0' }}>
            <CategoryBarChart data={productionChart} categoryKey="label" series={PRODUCTION_SERIES} height={220} />
          </div>
        ) : null}
        <DataTable
          caption="Reporte de producción"
          columns={productionColumns(productionGroup)}
          rows={productionRows}
          rowKey={(r) => `${r.period ?? ''}-${r.recipe ?? ''}`}
          isLoading={production.isPending}
          error={production.error}
          onRetry={() => void production.refetch()}
          emptyTitle="Sin lotes en el rango"
        />
      </Panel>

      <Panel
        title="Cumplimiento de órdenes"
        description="Órdenes creadas en el rango: planificado frente a real y entrega respecto a la fecha compromiso."
        actions={
          <ExportCsvButton
            path="/api/reports/orders"
            query={{ ...range, status: orderStatusFilter }}
            fallbackName="reporte_ordenes.csv"
          />
        }
        flush
      >
        <div className="filters">
          <SelectField
            label="Estado"
            value={orderStatusFilter}
            options={STATUS_OPTIONS}
            emptyLabel="Todos"
            onChange={(status) => update({ status })}
          />
        </div>
        <DataTable
          caption="Cumplimiento de órdenes"
          columns={ORDER_COLUMNS}
          rows={orders.data?.rows}
          rowKey={(r) => r.id}
          isLoading={orders.isPending}
          error={orders.error}
          onRetry={() => void orders.refetch()}
          emptyTitle="Sin órdenes creadas en el rango"
        />
      </Panel>
    </div>
  );
}
