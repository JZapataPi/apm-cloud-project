import { Link } from 'react-router-dom';
import type { Recipe } from '../api/types';
import { Icon } from '../components/Icon';
import { DataTable, type Column } from '../components/ui/DataTable';
import { useRecipes } from '../hooks/useRecipes';
import { fmtDec1, fmtInt } from '../lib/format';
import { routeLabel } from '../lib/labels';

const COLUMNS: Column<Recipe>[] = [
  {
    key: 'code',
    header: 'Código',
    render: (r) => (
      <Link to={`/recetas/${encodeURIComponent(r.code)}`} className="code">
        {r.code}
      </Link>
    ),
  },
  { key: 'name', header: 'Nombre', render: (r) => <span className="cell-strong">{r.name}</span> },
  { key: 'route', header: 'Ruta', render: (r) => <span className="nowrap">{routeLabel(r.route)}</span> },
  { key: 'presentation', header: 'Presentación', render: (r) => r.presentation ?? '—' },
  { key: 'flavor', header: 'Sabor', render: (r) => r.flavor ?? '—' },
  { key: 'fill', header: 'Llenado (ml)', align: 'right', render: (r) => fmtInt(r.fill_ml) },
  { key: 'speed', header: 'Vel. nominal (u/min)', align: 'right', render: (r) => fmtDec1(r.speed_nominal) },
  { key: 'twin', header: 'Vel. ref. gemelo (u/min)', align: 'right', render: (r) => fmtDec1(r.speed_ref_twin) },
  { key: 'target', header: 'Meta (u)', align: 'right', render: (r) => fmtInt(r.target_units) },
  { key: 'box', header: 'U/caja', align: 'right', render: (r) => fmtInt(r.units_per_box) },
  { key: 'sugar', header: 'Azúcar (%)', align: 'right', render: (r) => fmtDec1(r.sugar_pct) },
];

export default function RecipesPage() {
  const recipes = useRecipes();

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Productos y recetas</h1>
          <p className="page-header__sub">Recetas definidas en el SCADA. Abra una para ver su ficha, lista de materiales y desempeño.</p>
        </div>
      </div>

      <div className="notice">
        <Icon name="info" />
        <span>
          <strong>Las recetas son propiedad del SCADA.</strong> Node-RED las vuelve a sembrar al reiniciarse y controla la
          línea con su propia copia, así que los cambios hechos aquí son informativos para el MES.
        </span>
      </div>

      <section className="panel" aria-label="Listado de recetas">
        <DataTable
          caption="Recetas"
          columns={COLUMNS}
          rows={recipes.data}
          rowKey={(r) => r.code}
          isLoading={recipes.isPending}
          error={recipes.error}
          onRetry={() => void recipes.refetch()}
          emptyTitle="No hay recetas en la base de datos"
          emptyText="El SCADA siembra las recetas al arrancar Node-RED."
        />
      </section>
    </div>
  );
}
