import { useId } from 'react';
import { fmtInt } from '../../lib/format';

interface PaginationProps {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
  onPageSizeChange?: (size: number) => void;
  isFetching?: boolean;
}

const SIZES = [10, 20, 50, 100];

export function Pagination({ page, pageSize, total, onPageChange, onPageSizeChange, isFetching }: PaginationProps) {
  const sizeId = useId();
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);

  return (
    <nav className="pagination" aria-label="Paginación">
      <span aria-live="polite">
        {total === 0
          ? 'Sin registros'
          : `Mostrando ${fmtInt(from)}–${fmtInt(to)} de ${fmtInt(total)}`}
        {isFetching ? ' (actualizando…)' : ''}
      </span>
      <div className="pagination__controls">
        {onPageSizeChange ? (
          <span className="pagination__size">
            <label htmlFor={sizeId}>Filas</label>
            <select id={sizeId} value={pageSize} onChange={(e) => onPageSizeChange(Number(e.target.value))}>
              {SIZES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </span>
        ) : null}
        <button type="button" className="btn btn--small" onClick={() => onPageChange(page - 1)} disabled={page <= 1}>
          Anterior
        </button>
        <span className="tabular">
          Página {fmtInt(page)} de {fmtInt(pages)}
        </span>
        <button
          type="button"
          className="btn btn--small"
          onClick={() => onPageChange(page + 1)}
          disabled={page >= pages}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}
