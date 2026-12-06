import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import { getKpis, getSeries } from '../api/endpoints';
import type { CurrentBatch, Series } from '../api/types';
import { CategoryBarChart, OeeChart, RateChart } from '../components/charts/Charts';
import { LineStatusPanel } from '../components/dashboard/LineStatusPanel';
import { Panel, ProgressBar, Segmented } from '../components/ui/Controls';
import { Kpi, KpiBand } from '../components/ui/Kpi';
import { LabelBadge } from '../components/ui/StatusBadge';
import { EmptyState, ErrorState, Skeleton } from '../components/ui/States';
import { fmtDate, fmtDateTime, fmtDayHour, fmtDec1, fmtInt, fmtPct, fmtTime, fmtTimeSec } from '../lib/format';
import { batchStatus, routeLabel } from '../lib/labels';
import { chartColors } from '../lib/palette';
import { LIVE_REFETCH_MS } from '../lib/queryClient';
import { useUrlState } from '../hooks/useUrlState';

type Period = 'day' | 'shift';
type Range = '24h' | '7d';

const PERIOD_OPTIONS: { value: Period; label: string }[] = [
  { value: 'day', label: 'Día' },
  { value: 'shift', label: 'Turno' },
];

const RANGE_OPTIONS: { value: Range; label: string }[] = [
  { value: '24h', label: '24 h' },
  { value: '7d', label: '7 días' },
];

const PRODUCTION_SERIES = [
  { key: 'units_produced', name: 'Producido', color: chartColors.blue },
  { key: 'units_packaged', name: 'Empacado', color: chartColors.accent },
];

function CurrentBatchCard({ batch }: { batch: CurrentBatch }) {
  return (
    <article className="batch-card">
      <div className="batch-card__top">
        <div>
          <div className="batch-card__recipe">{batch.recipe_name ?? batch.recipe ?? 'Receta sin nombre'}</div>
          <Link to={`/lotes/${encodeURIComponent(batch.id)}`} className="batch-card__id code">
            {batch.id}
          </Link>
        </div>
        <LabelBadge value={batchStatus(batch.status)} />
      </div>
      <div className="batch-card__numbers">
        <span>
          <strong>{fmtInt(batch.units_produced)}</strong> de {fmtInt(batch.target_units)} u
        </span>
        <span>{fmtPct(batch.progress_pct)}</span>
      </div>
      <ProgressBar value={batch.progress_pct} label={`Avance del lote ${batch.id}`} accent />
      <div className="stat-inline">
        <span>
          OEE <strong>{fmtPct(batch.oee)}</strong>
        </span>
        <span>
          Tasa <strong>{fmtDec1(batch.rate_u_min)} u/min</strong>
        </span>
        <span>
          Inicio <strong>{fmtTime(batch.started_at)}</strong>
        </span>
        <span>{routeLabel(batch.route)}</span>
      </div>
    </article>
  );
}

function SeriesCharts({ series, range }: { series: Series; range: Range }) {
  const tick = range === '24h' ? fmtTime : fmtDayHour;
  const { oee, rate } = useMemo(() => {
    const oeePoints = series.oee.map((p) => ({
      t: p.bucket,
      availability: p.availability,
      performance: p.performance,
      quality: p.quality,
      oee: p.oee,
    }));
    const ratePoints = series.oee.map((p) => ({ t: p.bucket, rate: p.rate_u_min }));
    return { oee: oeePoints, rate: ratePoints };
  }, [series]);
  const production = useMemo(
    () =>
      series.production_by_recipe.map((r) => ({
        ...r,
        label: r.recipe_name ?? r.recipe ?? 'Sin receta',
      })),
    [series],
  );
  const hasOee = oee.length > 0;

  return (
    <>
      <Panel
        title="OEE en el tiempo"
        description={`Promedio por ${range === '24h' ? '15 minutos' : 'hora'} del OEE acumulado de los lotes.`}
      >
        {hasOee ? (
          <OeeChart data={oee} tickFormatter={tick} />
        ) : (
          <EmptyState title="Sin muestras de OEE en el rango">
            El SCADA registra el OEE cada 30 s mientras hay un lote en curso.
          </EmptyState>
        )}
      </Panel>
      <div className="grid-2">
        <Panel title="Producción por receta" description="Unidades de los lotes iniciados en el rango.">
          {production.length > 0 ? (
            <CategoryBarChart data={production} categoryKey="label" series={PRODUCTION_SERIES} height={240} />
          ) : (
            <EmptyState title="Sin lotes en el rango" />
          )}
        </Panel>
        <Panel title="Tasa de producción" description="Unidades por minuto, promedio por intervalo.">
          {hasOee ? <RateChart data={rate} tickFormatter={tick} /> : <EmptyState title="Sin datos de tasa en el rango" />}
        </Panel>
      </div>
    </>
  );
}

export default function DashboardPage() {
  // Period and range live in the URL (?periodo=turno&rango=7d) so the view can be shared.
  const { get, update } = useUrlState();
  const period: Period = get('periodo') === 'turno' ? 'shift' : 'day';
  const range: Range = get('rango') === '7d' ? '7d' : '24h';
  const setPeriod = (p: Period) => update({ periodo: p === 'shift' ? 'turno' : null });
  const setRange = (r: Range) => update({ rango: r === '7d' ? '7d' : null });

  const kpis = useQuery({
    queryKey: ['dashboard', 'kpis', period],
    queryFn: ({ signal }) => getKpis(period, signal),
    refetchInterval: LIVE_REFETCH_MS,
    placeholderData: keepPreviousData,
  });

  const series = useQuery({
    queryKey: ['dashboard', 'series', range],
    queryFn: ({ signal }) => getSeries(range, signal),
    refetchInterval: 60_000,
    placeholderData: keepPreviousData,
  });

  const k = kpis.data;
  const bySeverity: Record<string, number> = k?.active_alarms_by_severity ?? {};
  const critical = bySeverity.critical ?? 0;

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Panel de producción</h1>
          <p className="page-header__sub">
            {k
              ? `${k.window.period === 'day' ? `Día ${fmtDate(k.window.start)}` : `${k.window.label}, desde ${fmtDateTime(k.window.start)}`}. Hora de Bogotá, actualizado a las ${fmtTimeSec(k.generated_at)}.`
              : 'Cargando datos de la línea…'}
          </p>
        </div>
        <div className="page-header__actions">
          <Segmented label="Periodo de los indicadores" options={PERIOD_OPTIONS} value={period} onChange={setPeriod} />
        </div>
      </div>

      {kpis.isError && !k ? (
        <div className="panel">
          <ErrorState error={kpis.error} onRetry={() => void kpis.refetch()} />
        </div>
      ) : null}

      {k ? (
        <>
          <KpiBand label="Indicadores del periodo">
            <Kpi
              label="Unidades producidas"
              value={fmtInt(k.units_produced)}
              meta={`${fmtInt(k.units_packaged)} empacadas`}
            />
            <Kpi label="Lotes en curso" value={fmtInt(k.running_batches)} to="/lotes?status=RUNNING" />
            <Kpi label="Lotes completados" value={fmtInt(k.completed_batches)} meta="Completados o cerrados" />
            <Kpi
              label="OEE promedio"
              value={fmtPct(k.avg_oee)}
              meta={
                k.avg_oee == null
                  ? 'Sin muestras en el periodo'
                  : `D ${fmtPct(k.avg_availability)}, R ${fmtPct(k.avg_performance)}, C ${fmtPct(k.avg_quality)}`
              }
            />
            <Kpi
              label="Alarmas activas"
              value={fmtInt(k.active_alarms)}
              alert={critical > 0}
              to="/alarmas?active=true"
              meta={
                k.active_alarms === 0
                  ? 'Sin alarmas activas'
                  : `${fmtInt(critical)} críticas, ${fmtInt(bySeverity.high ?? 0)} altas, ${fmtInt(bySeverity.medium ?? 0)} medias`
              }
            />
          </KpiBand>

          <LineStatusPanel status={k.line_status} readingKey={k.generated_at} />

          <section className="stack" aria-labelledby="current-batches-title">
            <div className="split">
              <h2 id="current-batches-title">Lotes en curso</h2>
              <Link to="/lotes" className="text-sm">
                Ver todos los lotes
              </Link>
            </div>
            {k.current_batches.length > 0 ? (
              <div className="batch-cards">
                {k.current_batches.map((b) => (
                  <CurrentBatchCard key={b.id} batch={b} />
                ))}
              </div>
            ) : (
              <div className="panel">
                <EmptyState title="No hay lotes en curso">
                  El SCADA abre un lote automáticamente cuando arranca la máquina de bolsas o la envasadora.
                </EmptyState>
              </div>
            )}
          </section>
        </>
      ) : kpis.isPending ? (
        <>
          <Skeleton height={112} />
          <Skeleton height={190} />
        </>
      ) : null}

      <section className="stack" aria-labelledby="trends-title">
        <div className="split">
          <h2 id="trends-title">Tendencias</h2>
          <Segmented label="Rango de las gráficas" options={RANGE_OPTIONS} value={range} onChange={setRange} />
        </div>
        {series.data ? (
          <SeriesCharts series={series.data} range={range} />
        ) : series.isError ? (
          <div className="panel">
            <ErrorState error={series.error} onRetry={() => void series.refetch()} />
          </div>
        ) : (
          <Skeleton height={300} />
        )}
      </section>
    </div>
  );
}
