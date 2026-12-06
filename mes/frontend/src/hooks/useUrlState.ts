import { useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';

type Patch = Record<string, string | number | boolean | null | undefined>;

/**
 * Filters, tabs and pagination live in the URL so views can be shared, bookmarked and
 * restored with the back button. Changing any filter resets the page to 1.
 */
export function useUrlState() {
  const [params, setParams] = useSearchParams();

  const get = useCallback((key: string, fallback = '') => params.get(key) ?? fallback, [params]);

  const update = useCallback(
    (patch: Patch) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [key, value] of Object.entries(patch)) {
            if (value === null || value === undefined || value === '' || value === false) next.delete(key);
            else next.set(key, String(value));
          }
          if (!('page' in patch)) next.delete('page');
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );

  const page = Math.max(1, Number.parseInt(params.get('page') ?? '1', 10) || 1);
  const pageSize = clampSize(Number.parseInt(params.get('size') ?? '20', 10));

  return { params, get, update, page, pageSize };
}

function clampSize(n: number): number {
  if (!Number.isFinite(n) || n < 1) return 20;
  return Math.min(100, n);
}
