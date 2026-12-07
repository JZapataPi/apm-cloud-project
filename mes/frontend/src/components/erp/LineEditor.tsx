import type { DocLine, InventoryItem } from '../../api/types';
import { fmtCop, fmtQty } from '../../lib/format';
import { Icon } from '../Icon';
import { Field } from '../ui/Controls';
import { DataTable, type Column } from '../ui/DataTable';

export interface DraftLine {
  item_id: string;
  quantity: string;
  value: string;
}

export const emptyLine = (): DraftLine => ({ item_id: '', quantity: '', value: '' });

export function parseNum(v: string): number | null {
  if (!v.trim()) return null;
  const n = Number(v.replace(',', '.'));
  return Number.isFinite(n) ? n : Number.NaN;
}

/** Validates the draft lines; returns the error per line index (empty when valid). */
export function lineErrors(lines: DraftLine[]): Record<number, string> {
  const errors: Record<number, string> = {};
  lines.forEach((l, i) => {
    const qty = parseNum(l.quantity);
    const value = parseNum(l.value);
    if (!l.item_id) errors[i] = 'Seleccione el ítem.';
    else if (qty === null || Number.isNaN(qty) || qty <= 0) errors[i] = 'Cantidad mayor que cero.';
    else if (value !== null && (Number.isNaN(value) || value < 0)) errors[i] = 'Valor no válido.';
  });
  return errors;
}

export function draftTotal(lines: DraftLine[]): number | null {
  let total = 0;
  let priced = false;
  for (const l of lines) {
    const qty = parseNum(l.quantity);
    const value = parseNum(l.value);
    if (qty === null || value === null || Number.isNaN(qty) || Number.isNaN(value)) continue;
    priced = true;
    total += qty * value;
  }
  return priced ? total : null;
}

/** Editable list of document lines: item, quantity and unit value (cost or price). */
export function LineEditor({
  items,
  lines,
  onChange,
  valueLabel,
  errors,
  showStock = false,
}: {
  items: InventoryItem[];
  lines: DraftLine[];
  onChange: (lines: DraftLine[]) => void;
  valueLabel: string;
  errors: Record<number, string>;
  showStock?: boolean;
}) {
  const set = (index: number, patch: Partial<DraftLine>) =>
    onChange(lines.map((l, i) => (i === index ? { ...l, ...patch } : l)));

  const pickItem = (index: number, itemId: string) => {
    const item = items.find((i) => String(i.id) === itemId);
    const current = lines[index];
    set(index, {
      item_id: itemId,
      // Prefill the unit value from the item cost the first time.
      value: current.value || (item?.unit_cost != null ? String(item.unit_cost) : ''),
    });
  };

  const total = draftTotal(lines);

  return (
    <div className="doc-lines">
      {lines.map((line, index) => {
        const item = items.find((i) => String(i.id) === line.item_id);
        return (
          <div className="doc-line" key={index}>
            <Field
              label={`Ítem ${index + 1}`}
              name={`item-${index}`}
              error={errors[index]}
              hint={item && showStock ? `Disponible: ${fmtQty(item.current_stock)} ${item.uom}` : undefined}
            >
              {(p) => (
                <select {...p} value={line.item_id} onChange={(e) => pickItem(index, e.target.value)}>
                  <option value="">Seleccione un ítem</option>
                  {items.map((i) => (
                    <option key={i.id} value={i.id}>
                      {`${i.sku} · ${i.name}`}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field label={item ? `Cantidad (${item.uom})` : 'Cantidad'} name={`qty-${index}`}>
              {(p) => (
                <input
                  {...p}
                  type="number"
                  inputMode="decimal"
                  min={0}
                  step="any"
                  value={line.quantity}
                  onChange={(e) => set(index, { quantity: e.target.value })}
                />
              )}
            </Field>
            <Field label={valueLabel} name={`value-${index}`}>
              {(p) => (
                <input
                  {...p}
                  type="number"
                  inputMode="decimal"
                  min={0}
                  step="any"
                  value={line.value}
                  onChange={(e) => set(index, { value: e.target.value })}
                />
              )}
            </Field>
            <button
              type="button"
              className="btn btn--quiet btn--icon"
              onClick={() => onChange(lines.length > 1 ? lines.filter((_, i) => i !== index) : [emptyLine()])}
              aria-label={`Quitar ítem ${index + 1}`}
              title="Quitar línea"
            >
              <Icon name="trash" />
            </button>
          </div>
        );
      })}
      <div className="btn-row" style={{ justifyContent: 'space-between' }}>
        <button
          type="button"
          className="btn btn--small"
          onClick={() => onChange([...lines, emptyLine()])}
          disabled={lines.length >= 50}
        >
          <Icon name="plus" />
          Agregar línea
        </button>
        <span className="doc-total">
          <span>Total</span>
          <span>{fmtCop(total)}</span>
        </span>
      </div>
    </div>
  );
}

/** Read-only lines of a saved document. */
export function LinesTable({ lines, valueLabel, showStock = false }: { lines: DocLine[]; valueLabel: string; showStock?: boolean }) {
  const columns: Column<DocLine>[] = [
    {
      key: 'item',
      header: 'Ítem',
      render: (l) => (
        <>
          <span className="code">{l.sku}</span> {l.item_name}
        </>
      ),
    },
    { key: 'qty', header: 'Cantidad', align: 'right', render: (l) => `${fmtQty(l.quantity)} ${l.uom}` },
    { key: 'value', header: valueLabel, align: 'right', render: (l) => fmtCop(l.unit_value) },
    { key: 'subtotal', header: 'Subtotal', align: 'right', render: (l) => fmtCop(l.subtotal) },
  ];
  if (showStock) {
    columns.push({ key: 'stock', header: 'Stock actual', align: 'right', render: (l) => `${fmtQty(l.current_stock)} ${l.uom}` });
  }
  return (
    <DataTable
      caption="Líneas del documento"
      columns={columns}
      rows={lines}
      rowKey={(l) => l.item_id}
      rowAlert={(l) => showStock && l.current_stock < l.quantity}
    />
  );
}
