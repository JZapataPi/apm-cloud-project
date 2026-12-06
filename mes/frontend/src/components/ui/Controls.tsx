import { useId, type KeyboardEvent, type ReactNode } from 'react';
import { clampPct, fmtPct } from '../../lib/format';

interface SegmentedOption<V extends string> {
  value: V;
  label: string;
}

/** Toggle group (Día/Turno, 24 h/7 días). Each option is a pressed/unpressed button. */
export function Segmented<V extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: SegmentedOption<V>[];
  value: V;
  onChange: (value: V) => void;
}) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={o.value === value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

interface TabDef<V extends string> {
  value: V;
  label: string;
  count?: number;
}

export function Tabs<V extends string>({
  label,
  tabs,
  value,
  onChange,
  idPrefix,
}: {
  label: string;
  tabs: TabDef<V>[];
  value: V;
  onChange: (value: V) => void;
  idPrefix: string;
}) {
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const index = tabs.findIndex((t) => t.value === value);
    const delta = e.key === 'ArrowRight' ? 1 : -1;
    const next = tabs[(index + delta + tabs.length) % tabs.length];
    onChange(next.value);
    document.getElementById(`${idPrefix}-tab-${next.value}`)?.focus();
  };
  return (
    <div className="tabs" role="tablist" aria-label={label} onKeyDown={onKeyDown}>
      {tabs.map((t) => {
        const selected = t.value === value;
        return (
          <button
            key={t.value}
            id={`${idPrefix}-tab-${t.value}`}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={`${idPrefix}-panel`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(t.value)}
          >
            {t.label}
            {t.count ? (
              <span className="tab-count" aria-label={`${t.count} con alerta`}>
                {t.count}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}

export function ProgressBar({ value, label, accent = false }: { value: number | null; label: string; accent?: boolean }) {
  const pct = clampPct(value);
  return (
    <div
      className={accent ? 'progress progress--accent' : 'progress'}
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(pct)}
      aria-valuetext={fmtPct(value)}
    >
      <div className="progress__bar" style={{ width: `${pct}%` }} />
    </div>
  );
}

/**
 * Labelled form control wrapper; pass the control as a render function receiving its
 * id, name and ARIA wiring. Non-auth fields get autocomplete="off" by default.
 */
export function Field({
  label,
  name,
  hint,
  error,
  className,
  children,
}: {
  label: string;
  name?: string;
  hint?: ReactNode;
  error?: string | null;
  className?: string;
  children: (props: {
    id: string;
    name?: string;
    autoComplete: string;
    'aria-describedby'?: string;
    'aria-invalid'?: true;
  }) => ReactNode;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(' ') || undefined;
  return (
    <div className={className ? `field ${className}` : 'field'}>
      <label htmlFor={id}>{label}</label>
      {children({
        id,
        name,
        autoComplete: 'off',
        'aria-describedby': describedBy,
        'aria-invalid': error ? true : undefined,
      })}
      {hint ? (
        <span id={hintId} className="field__hint">
          {hint}
        </span>
      ) : null}
      {error ? (
        <span id={errorId} className="field__error">
          {error}
        </span>
      ) : null}
    </div>
  );
}

export function Panel({
  title,
  description,
  actions,
  children,
  flush = false,
  headingLevel = 2,
}: {
  title?: string;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  flush?: boolean;
  headingLevel?: 2 | 3;
}) {
  const Heading = headingLevel === 3 ? 'h3' : 'h2';
  return (
    <section className="panel">
      {title ? (
        <div className="panel__header">
          <div>
            <Heading>{title}</Heading>
            {description ? <p>{description}</p> : null}
          </div>
          {actions ? <div className="btn-row">{actions}</div> : null}
        </div>
      ) : null}
      <div className={flush ? 'panel__body panel__body--flush' : 'panel__body'}>{children}</div>
    </section>
  );
}
