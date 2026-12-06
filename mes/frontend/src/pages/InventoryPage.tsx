import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { getStock, listItems, listMovements } from '../api/endpoints';
import type { Category, InventoryItem, Movement } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { canWriteInventory } from '../auth/roles';
import { Icon } from '../components/Icon';
import { ItemFormModal } from '../components/inventory/ItemFormModal';
import { MovementFormModal } from '../components/inventory/MovementFormModal';
import { Tabs } from '../components/ui/Controls';
import { DataTable, type Column } from '../components/ui/DataTable';
import { DateRange } from '../components/ui/DateRange';
import { Kpi, KpiBand } from '../components/ui/Kpi';
import { Pagination } from '../components/ui/Pagination';
import { SearchInput } from '../components/ui/SearchInput';
import { SelectField } from '../components/ui/SelectField';
import { StatusBadge } from '../components/ui/StatusBadge';
import { useUrlState } from '../hooks/useUrlState';
import { fmtCop, fmtDateTime, fmtInt, fmtQty } from '../lib/format';
import { CATEGORY_LABEL, MOVEMENT_LABEL, categoryLabel, movementLabel } from '../lib/labels';

type Tab = 'stock' | 'items' | 'movements';

const CATEGORY_OPTIONS = (Object.keys(CATEGORY_LABEL) as Category[]).map((c) => ({ value: c, label: CATEGORY_LABEL[c] }));
const TYPE_OPTIONS = (Object.keys(MOVEMENT_LABEL) as (keyof typeof MOVEMENT_LABEL)[]).map((t) => ({
  value: t,
  label: MOVEMENT_LABEL[t],
}));

function stockBadge(item: InventoryItem) {
  return item.low_stock ? (
    <StatusBadge tone="warning" label="Bajo mínimo" />
  ) : (
    <StatusBadge tone="info" label="Disponible" />
  );
}

function itemColumns(actions?: (item: InventoryItem) => ReactNode): Column<InventoryItem>[] {
  const cols: Column<InventoryItem>[] = [
    { key: 'sku', header: 'SKU', render: (i) => <span className="code cell-strong">{i.sku}</span> },
    { key: 'name', header: 'Nombre', render: (i) => i.name },
    { key: 'cat', header: 'Categoría', render: (i) => categoryLabel(i.category) },
    { key: 'stock', header: 'Stock actual', align: 'right', render: (i) => `${fmtQty(i.current_stock)} ${i.uom}` },
    { key: 'min', header: 'Mínimo', align: 'right', render: (i) => `${fmtQty(i.min_stock)} ${i.uom}` },
    { key: 'cost', header: 'Costo unitario', align: 'right', render: (i) => fmtCop(i.unit_cost) },
    { key: 'value', header: 'Valor en stock', align: 'right', render: (i) => fmtCop(i.stock_value) },
    { key: 'state', header: 'Estado', render: stockBadge },
  ];
  if (actions) {
    cols.push({
      key: 'actions',
      header: <span className="visually-hidden">Acciones</span>,
      align: 'right',
      render: actions,
    });
  }
  return cols;
}

const MOVEMENT_COLUMNS: Column<Movement>[] = [
  { key: 'at', header: 'Fecha', render: (m) => <span className="nowrap">{fmtDateTime(m.created_at)}</span> },
  {
    key: 'item',
    header: 'Ítem',
    render: (m) => (
      <span>
        <span className="code cell-strong">{m.sku}</span> {m.item_name}
      </span>
    ),
  },
  {
    key: 'type',
    header: 'Tipo',
    render: (m) => <StatusBadge tone={m.type === 'IN' ? 'info' : m.type === 'OUT' ? 'neutral' : 'active'} label={movementLabel(m.type)} />,
  },
  {
    key: 'qty',
    header: 'Cantidad',
    align: 'right',
    render: (m) => {
      const signed = m.type === 'OUT' ? -m.quantity : m.quantity;
      return `${signed > 0 ? '+' : ''}${fmtQty(signed)} ${m.uom}`;
    },
  },
  { key: 'reason', header: 'Motivo', render: (m) => <span className="cell-wrap">{m.reason ?? '—'}</span> },
  { key: 'ref', header: 'Referencia', render: (m) => <span className="code">{m.ref ?? '—'}</span> },
  { key: 'by', header: 'Usuario', render: (m) => m.created_by ?? '—' },
];

function StockTab({ onMove }: { onMove?: (item: InventoryItem) => void }) {
  const stock = useQuery({ queryKey: ['inventory', 'stock'], queryFn: ({ signal }) => getStock(signal) });
  const data = stock.data;
  const low = data ? data.items.filter((i) => i.low_stock) : [];

  return (
    <div className="stack" style={{ gap: 20 }}>
      {data ? (
        <KpiBand label="Resumen de inventario">
          <Kpi label="Ítems" value={fmtInt(data.summary.total_items)} />
          <Kpi label="Bajo mínimo" value={fmtInt(data.summary.low_stock_count)} alert={data.summary.low_stock_count > 0} />
          <Kpi label="Valor del inventario" value={fmtCop(data.summary.total_value)} />
          <Kpi
            label="Por categoría"
            value={fmtInt(Object.keys(data.summary.by_category).length)}
            meta={Object.entries(data.summary.by_category)
              .map(([c, n]) => `${categoryLabel(c)}: ${fmtInt(n)}`)
              .join(', ')}
          />
        </KpiBand>
      ) : null}

      {low.length > 0 ? (
        <div className="notice notice--warning" role="status">
          <Icon name="alert" />
          <span>
            <strong>
              {low.length === 1 ? '1 ítem está' : `${fmtInt(low.length)} ítems están`} por debajo del stock mínimo:
            </strong>{' '}
            {low.map((i) => `${i.name} (${fmtQty(i.current_stock)} de ${fmtQty(i.min_stock)} ${i.uom})`).join('; ')}.
          </span>
        </div>
      ) : null}

      <section className="panel" aria-label="Stock por ítem">
        <DataTable
          caption="Stock por ítem"
          columns={itemColumns(
            onMove
              ? (i) => (
                  <div className="row-actions">
                    <button type="button" className="btn btn--small" onClick={() => onMove(i)} aria-label={`Registrar movimiento de ${i.name}`}>
                      <Icon name="movement" />
                      Movimiento
                    </button>
                  </div>
                )
              : undefined,
          )}
          rows={data?.items}
          rowKey={(i) => i.id}
          rowAlert={(i) => i.low_stock}
          isLoading={stock.isPending}
          error={stock.error}
          onRetry={() => void stock.refetch()}
          emptyTitle="El inventario está vacío"
        />
      </section>
    </div>
  );
}

function ItemsTab({ onEdit, onMove }: { onEdit?: (item: InventoryItem) => void; onMove?: (item: InventoryItem) => void }) {
  const { get, update, page, pageSize } = useUrlState();
  const filters = { category: get('category'), q: get('q'), low_stock: get('low') === '1' ? true : undefined };
  const query = useQuery({
    queryKey: ['inventory', 'items', filters, page, pageSize],
    queryFn: ({ signal }) => listItems({ ...filters, page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
  });

  const columns = itemColumns(
    onEdit && onMove
      ? (i) => (
          <div className="row-actions">
            <button type="button" className="btn btn--small" onClick={() => onEdit(i)} aria-label={`Editar ${i.name}`}>
              <Icon name="edit" />
              Editar
            </button>
            <button type="button" className="btn btn--small" onClick={() => onMove(i)} aria-label={`Registrar movimiento de ${i.name}`}>
              <Icon name="movement" />
              Movimiento
            </button>
          </div>
        )
      : undefined,
  );

  return (
    <section className="panel" aria-label="Ítems de inventario">
      <div className="filters">
        <SearchInput label="Buscar" value={filters.q} onChange={(q) => update({ q })} placeholder="SKU o nombre…" />
        <SelectField
          label="Categoría"
          value={filters.category}
          options={CATEGORY_OPTIONS}
          emptyLabel="Todas"
          onChange={(category) => update({ category })}
        />
        <label className="check" style={{ minHeight: 38 }}>
          <input type="checkbox" checked={Boolean(filters.low_stock)} onChange={(e) => update({ low: e.target.checked ? '1' : null })} />
          Solo bajo mínimo
        </label>
      </div>
      <DataTable
        caption="Ítems de inventario"
        columns={columns}
        rows={query.data?.items}
        rowKey={(i) => i.id}
        rowAlert={(i) => i.low_stock}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        emptyTitle="Ningún ítem coincide con los filtros"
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
  );
}

function MovementsTab() {
  const { get, update, page, pageSize } = useUrlState();
  const stock = useQuery({ queryKey: ['inventory', 'stock'], queryFn: ({ signal }) => getStock(signal) });
  const filters = { item_id: get('item'), type: get('type'), ref: get('ref'), from: get('from'), to: get('to') };
  const query = useQuery({
    queryKey: ['inventory', 'movements', filters, page, pageSize],
    queryFn: ({ signal }) => listMovements({ ...filters, page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
  });
  const itemOptions = (stock.data?.items ?? []).map((i) => ({ value: String(i.id), label: `${i.sku}: ${i.name}` }));
  const hasFilters = Object.values(filters).some(Boolean);

  return (
    <section className="panel" aria-label="Movimientos de inventario">
      <div className="filters">
        <SelectField label="Ítem" value={filters.item_id} options={itemOptions} emptyLabel="Todos" onChange={(item) => update({ item })} />
        <SelectField label="Tipo" value={filters.type} options={TYPE_OPTIONS} emptyLabel="Todos" onChange={(type) => update({ type })} />
        <SearchInput label="Referencia" value={filters.ref} onChange={(ref) => update({ ref })} placeholder="L-2025…" />
        <DateRange from={filters.from} to={filters.to} onChange={(r) => update(r)} />
        {hasFilters ? (
          <button
            type="button"
            className="btn btn--quiet"
            onClick={() => update({ item: null, type: null, ref: null, from: null, to: null })}
          >
            Limpiar filtros
          </button>
        ) : null}
      </div>
      <DataTable
        caption="Movimientos de inventario"
        columns={MOVEMENT_COLUMNS}
        rows={query.data?.items}
        rowKey={(m) => m.id}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        emptyTitle={hasFilters ? 'Ningún movimiento coincide con los filtros' : 'Aún no hay movimientos'}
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
  );
}

const TAB_LABELS: Record<Tab, string> = { stock: 'Stock', items: 'Ítems', movements: 'Movimientos' };

export default function InventoryPage() {
  const { user } = useAuth();
  const canWrite = canWriteInventory(user?.role);
  const { get, update } = useUrlState();
  const rawTab = get('tab', 'stock');
  const tab: Tab = rawTab === 'items' || rawTab === 'movements' ? rawTab : 'stock';

  const stock = useQuery({ queryKey: ['inventory', 'stock'], queryFn: ({ signal }) => getStock(signal) });
  const lowCount = stock.data?.summary.low_stock_count ?? 0;

  const [itemModal, setItemModal] = useState<{ open: boolean; item?: InventoryItem }>({ open: false });
  const [movementModal, setMovementModal] = useState<{ open: boolean; itemId?: number }>({ open: false });

  const onEdit = canWrite ? (item: InventoryItem) => setItemModal({ open: true, item }) : undefined;
  const onMove = canWrite ? (item: InventoryItem) => setMovementModal({ open: true, itemId: item.id }) : undefined;

  const changeTab = (next: Tab) => {
    // Each tab has its own filters: start clean when switching.
    const reset: Record<string, null> = {};
    for (const key of ['q', 'category', 'low', 'item', 'type', 'ref', 'from', 'to', 'size']) reset[key] = null;
    update({ ...reset, tab: next === 'stock' ? null : next });
  };

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Inventario</h1>
          <p className="page-header__sub">Materias primas, empaques y producto terminado de la planta.</p>
        </div>
        {canWrite ? (
          <div className="page-header__actions">
            <button type="button" className="btn" onClick={() => setItemModal({ open: true })}>
              <Icon name="plus" />
              Nuevo ítem
            </button>
            <button type="button" className="btn btn--primary" onClick={() => setMovementModal({ open: true })}>
              <Icon name="movement" />
              Registrar movimiento
            </button>
          </div>
        ) : null}
      </div>

      <Tabs
        label="Vistas de inventario"
        idPrefix="inventory"
        value={tab}
        onChange={changeTab}
        tabs={[
          { value: 'stock', label: TAB_LABELS.stock, count: lowCount },
          { value: 'items', label: TAB_LABELS.items },
          { value: 'movements', label: TAB_LABELS.movements },
        ]}
      />

      <div id="inventory-panel" role="tabpanel" aria-labelledby={`inventory-tab-${tab}`}>
        {tab === 'stock' ? <StockTab onMove={onMove} /> : null}
        {tab === 'items' ? <ItemsTab onEdit={onEdit} onMove={onMove} /> : null}
        {tab === 'movements' ? <MovementsTab /> : null}
      </div>

      <ItemFormModal open={itemModal.open} item={itemModal.item} onClose={() => setItemModal({ open: false })} />
      <MovementFormModal
        open={movementModal.open}
        itemId={movementModal.itemId}
        onClose={() => setMovementModal({ open: false })}
      />
    </div>
  );
}
