import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { getRecipe } from '../api/endpoints';
import type { BomLine } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { canEditRecipes } from '../auth/roles';
import { Icon } from '../components/Icon';
import { RecipeEditModal } from '../components/recipes/RecipeEditModal';
import { Panel } from '../components/ui/Controls';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Kpi, KpiBand } from '../components/ui/Kpi';
import { ErrorState, PageLoading } from '../components/ui/States';
import { fmtCop, fmtDateTime, fmtDec1, fmtInt, fmtPct, fmtQty } from '../lib/format';
import { categoryLabel, routeLabel } from '../lib/labels';

const BOM_COLUMNS: Column<BomLine>[] = [
  {
    key: 'item',
    header: 'Material',
    render: (l) => (
      <span>
        <span className="cell-strong">{l.name}</span> <span className="muted code">{l.sku}</span>
      </span>
    ),
  },
  { key: 'cat', header: 'Categoría', render: (l) => categoryLabel(l.category) },
  { key: 'qty', header: 'Cantidad por lote', align: 'right', render: (l) => `${fmtQty(l.qty_per_batch)} ${l.uom}` },
  { key: 'unit', header: 'Costo unitario', align: 'right', render: (l) => fmtCop(l.unit_cost) },
  { key: 'cost', header: 'Costo por lote', align: 'right', render: (l) => fmtCop(l.line_cost) },
];

export default function RecipeDetailPage() {
  const { code = '' } = useParams();
  const { user } = useAuth();
  const [editing, setEditing] = useState(false);

  const query = useQuery({
    queryKey: ['recipes', 'detail', code],
    queryFn: ({ signal }) => getRecipe(code, signal),
    enabled: code !== '',
  });

  if (query.isPending) return <PageLoading />;
  if (query.isError || !query.data) {
    return (
      <div className="page">
        <div className="panel">
          <ErrorState error={query.error} onRetry={() => void query.refetch()} title="No se pudo cargar la receta" />
        </div>
      </div>
    );
  }

  const r = query.data;
  const s = r.stats;

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <nav className="breadcrumb" aria-label="Ruta de navegación">
            <Link to="/recetas">Recetas</Link> / {r.code}
          </nav>
          <h1>{r.name ?? r.code}</h1>
          <p className="page-header__sub">
            {r.code}, {r.presentation ?? 'sin presentación'}, {routeLabel(r.route)}
          </p>
        </div>
        {canEditRecipes(user?.role) ? (
          <div className="page-header__actions">
            <button type="button" className="btn btn--primary" onClick={() => setEditing(true)}>
              <Icon name="edit" />
              Editar receta
            </button>
          </div>
        ) : null}
      </div>

      <KpiBand label="Desempeño histórico">
        <Kpi label="Lotes producidos" value={fmtInt(s.batch_count)} to={`/lotes?recipe=${encodeURIComponent(r.code)}`} />
        <Kpi label="Unidades producidas" value={fmtInt(s.total_produced)} meta={`${fmtInt(s.total_packaged)} empacadas`} />
        <Kpi label="OEE final promedio" value={fmtPct(s.avg_final_oee)} meta="último muestreo de cada lote" />
        <Kpi label="Último lote" value={<span style={{ fontSize: 'var(--text-lg)' }}>{fmtDateTime(s.last_batch_at)}</span>} />
      </KpiBand>

      <Panel title="Ficha del producto">
        <dl className="facts">
          <div>
            <dt>Código</dt>
            <dd className="code">{r.code}</dd>
          </div>
          <div>
            <dt>Ruta</dt>
            <dd>{routeLabel(r.route)}</dd>
          </div>
          <div>
            <dt>Presentación</dt>
            <dd>{r.presentation ?? '—'}</dd>
          </div>
          <div>
            <dt>Llenado</dt>
            <dd>{fmtInt(r.fill_ml)} ml</dd>
          </div>
          <div>
            <dt>Sabor</dt>
            <dd>{r.flavor ?? '—'}</dd>
          </div>
          <div>
            <dt>Fruta</dt>
            <dd>{r.fruit ?? '—'}</dd>
          </div>
          <div>
            <dt>Azúcar</dt>
            <dd>{fmtPct(r.sugar_pct)}</dd>
          </div>
          <div>
            <dt>Meta por lote</dt>
            <dd>{fmtInt(r.target_units)} u</dd>
          </div>
          <div>
            <dt>Unidades por caja</dt>
            <dd>{fmtInt(r.units_per_box)}</dd>
          </div>
          <div>
            <dt>Velocidad nominal</dt>
            <dd>{fmtDec1(r.speed_nominal)} u/min</dd>
          </div>
          <div>
            <dt>Velocidad ref. gemelo</dt>
            <dd>{fmtDec1(r.speed_ref_twin)} u/min (calibrada, usada por el SCADA para el OEE)</dd>
          </div>
        </dl>
      </Panel>

      <Panel
        title="Lista de materiales por lote"
        description={`Lote estándar de 550 L. Costo teórico del lote: ${fmtCop(r.bom_cost)}.`}
        flush
      >
        <DataTable
          caption="Lista de materiales de la receta"
          columns={BOM_COLUMNS}
          rows={r.components}
          rowKey={(l) => l.item_id}
          emptyTitle="Sin lista de materiales"
          emptyText="Los componentes se siembran al iniciar el backend del MES si la receta existe."
        />
      </Panel>

      <div className="notice">
        <Icon name="info" />
        <span>{r.scada_notice}</span>
      </div>

      {canEditRecipes(user?.role) ? <RecipeEditModal open={editing} onClose={() => setEditing(false)} recipe={r} /> : null}
    </div>
  );
}
