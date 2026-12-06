import type { ReactNode } from 'react';
import { errorMessage } from '../../api/client';
import { Icon } from '../Icon';

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="state">
      <Icon name="empty" />
      <p className="state__title">{title}</p>
      {children ? <p>{children}</p> : null}
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry, title = 'No se pudieron cargar los datos' }: {
  error: unknown;
  onRetry?: () => void;
  title?: string;
}) {
  return (
    <div className="state state--error" role="alert">
      <Icon name="alert" />
      <p className="state__title">{title}</p>
      <p>{errorMessage(error)}</p>
      {onRetry ? (
        <button type="button" className="btn btn--small" onClick={onRetry}>
          Reintentar
        </button>
      ) : null}
    </div>
  );
}

export function Skeleton({ height = 16, width = '100%' }: { height?: number; width?: number | string }) {
  return <span className="skeleton" style={{ height, width }} aria-hidden="true" />;
}

export function SkeletonRows({ rows = 6 }: { rows?: number }) {
  return (
    <div className="stack" style={{ padding: 16 }} aria-busy="true" aria-label="Cargando">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} height={18} />
      ))}
    </div>
  );
}

export function PageLoading() {
  return (
    <div className="page-loading" aria-busy="true" aria-label="Cargando página">
      <Skeleton height={32} width="40%" />
      <Skeleton height={110} />
      <Skeleton height={280} />
    </div>
  );
}
