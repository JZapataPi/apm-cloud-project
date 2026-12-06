import type { ReactNode } from 'react';
import { EmptyState, ErrorState, SkeletonRows } from './States';

export interface Column<T> {
  key: string;
  header: ReactNode;
  render: (row: T) => ReactNode;
  align?: 'left' | 'right' | 'center';
  /** Accessible header text when `header` is not plain text. */
  headerLabel?: string;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[] | undefined;
  rowKey: (row: T) => string | number;
  caption: string;
  isLoading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  emptyTitle?: string;
  emptyText?: ReactNode;
  rowAlert?: (row: T) => boolean;
  footer?: ReactNode;
}

function alignClass(align: Column<unknown>['align']) {
  if (align === 'right') return 'num';
  if (align === 'center') return 'center';
  return undefined;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  caption,
  isLoading = false,
  error,
  onRetry,
  emptyTitle = 'Sin resultados',
  emptyText,
  rowAlert,
  footer,
}: DataTableProps<T>) {
  let content: ReactNode;
  if (error && !rows) {
    content = <ErrorState error={error} onRetry={onRetry} />;
  } else if (isLoading && !rows) {
    content = <SkeletonRows />;
  } else if (!rows || rows.length === 0) {
    content = <EmptyState title={emptyTitle}>{emptyText}</EmptyState>;
  } else {
    content = (
      <div className="table-wrap">
        <table className="data">
          <caption className="visually-hidden">{caption}</caption>
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c.key} scope="col" className={alignClass(c.align)} aria-label={c.headerLabel}>
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={rowKey(row)} data-alert={rowAlert?.(row) ? 'true' : undefined}>
                {columns.map((c) => (
                  <td key={c.key} className={alignClass(c.align)}>
                    {c.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <>
      {content}
      {footer}
    </>
  );
}
