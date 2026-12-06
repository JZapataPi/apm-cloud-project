import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

interface KpiProps {
  label: string;
  value: ReactNode;
  meta?: ReactNode;
  alert?: boolean;
  to?: string;
}

/** One cell of a KPI band; the band draws the shared separators. */
export function Kpi({ label, value, meta, alert = false, to }: KpiProps) {
  const body = (
    <>
      <span className="kpi__label">{label}</span>
      <span className="kpi__value">{value}</span>
      {meta ? <div className="kpi__meta">{meta}</div> : null}
    </>
  );
  return (
    <div className={alert ? 'kpi kpi--alert' : 'kpi'}>
      {to ? (
        <Link to={to} className="stack" style={{ gap: 4 }}>
          {body}
        </Link>
      ) : (
        body
      )}
    </div>
  );
}

export function KpiBand({ children, label }: { children: ReactNode; label: string }) {
  return (
    <section className="kpi-band" aria-label={label}>
      {children}
    </section>
  );
}
