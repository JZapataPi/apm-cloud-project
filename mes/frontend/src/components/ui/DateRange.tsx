import { useId } from 'react';

interface DateRangeProps {
  from: string;
  to: string;
  onChange: (range: { from: string; to: string }) => void;
  fromLabel?: string;
  toLabel?: string;
}

/** Two native date inputs (YYYY-MM-DD). The API reads them as plant-local days. */
export function DateRange({ from, to, onChange, fromLabel = 'Desde', toLabel = 'Hasta' }: DateRangeProps) {
  const fromId = useId();
  const toId = useId();
  return (
    <>
      <div className="field">
        <label htmlFor={fromId}>{fromLabel}</label>
        <input
          id={fromId}
          name="from"
          type="date"
          autoComplete="off"
          value={from}
          max={to || undefined}
          onChange={(e) => onChange({ from: e.target.value, to })}
        />
      </div>
      <div className="field">
        <label htmlFor={toId}>{toLabel}</label>
        <input
          id={toId}
          name="to"
          type="date"
          autoComplete="off"
          value={to}
          min={from || undefined}
          onChange={(e) => onChange({ from, to: e.target.value })}
        />
      </div>
    </>
  );
}
