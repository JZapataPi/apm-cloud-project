import { LOCALE, PLANT_TIME_ZONE } from './config';

// Formatters are created once (Intl constructors are expensive) and always use the
// plant time zone, whatever the browser's zone is. The API returns ISO 8601 with offset.

const dateTimeFmt = new Intl.DateTimeFormat(LOCALE, {
  timeZone: PLANT_TIME_ZONE,
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
});

const dateTimeSecFmt = new Intl.DateTimeFormat(LOCALE, {
  timeZone: PLANT_TIME_ZONE,
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hour12: false,
});

const timeFmt = new Intl.DateTimeFormat(LOCALE, {
  timeZone: PLANT_TIME_ZONE,
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
});

const timeSecFmt = new Intl.DateTimeFormat(LOCALE, {
  timeZone: PLANT_TIME_ZONE,
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hour12: false,
});

const dayHourFmt = new Intl.DateTimeFormat(LOCALE, {
  timeZone: PLANT_TIME_ZONE,
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  hour12: false,
});

const dateFmt = new Intl.DateTimeFormat(LOCALE, {
  timeZone: PLANT_TIME_ZONE,
  day: '2-digit',
  month: 'short',
  year: 'numeric',
});

// Calendar dates (YYYY-MM-DD, no time) are not instants: format them in UTC so the
// day never shifts.
const calendarDateFmt = new Intl.DateTimeFormat(LOCALE, {
  timeZone: 'UTC',
  day: '2-digit',
  month: 'short',
  year: 'numeric',
});

const calendarShortFmt = new Intl.DateTimeFormat(LOCALE, {
  timeZone: 'UTC',
  day: '2-digit',
  month: 'short',
});

const isoDayFmt = new Intl.DateTimeFormat('en-CA', {
  timeZone: PLANT_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

const intFmt = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const dec1Fmt = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const qtyFmt = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 3 });
const copFmt = new Intl.NumberFormat(LOCALE, {
  style: 'currency',
  currency: 'COP',
  maximumFractionDigits: 0,
});

const DASH = '—';
const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

function toDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

function isNum(value: number | null | undefined): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

/** 12 mar 2025, 14:05 (America/Bogota). */
export function fmtDateTime(value: string | null | undefined): string {
  const d = toDate(value);
  return d ? dateTimeFmt.format(d) : DASH;
}

/** 12 mar, 14:05:09 (America/Bogota). */
export function fmtDateTimeSec(value: string | null | undefined): string {
  const d = toDate(value);
  return d ? dateTimeSecFmt.format(d) : DASH;
}

export function fmtTime(value: string | null | undefined): string {
  const d = toDate(value);
  return d ? timeFmt.format(d) : DASH;
}

export function fmtTimeSec(value: string | null | undefined): string {
  const d = toDate(value);
  return d ? timeSecFmt.format(d) : DASH;
}

export function fmtDayHour(value: string | null | undefined): string {
  const d = toDate(value);
  return d ? `${dayHourFmt.format(d)}\u00a0h` : DASH;
}

/** Date of an instant in the plant time zone. */
export function fmtDate(value: string | null | undefined): string {
  const d = toDate(value);
  return d ? dateFmt.format(d) : DASH;
}

/** Calendar date (YYYY-MM-DD) such as due_date or a report day. */
export function fmtCalendarDate(value: string | null | undefined, short = false): string {
  if (!value) return DASH;
  if (!DATE_ONLY.test(value)) return fmtDate(value);
  const [y, m, d] = value.split('-').map(Number);
  const date = new Date(Date.UTC(y, m - 1, d));
  return (short ? calendarShortFmt : calendarDateFmt).format(date);
}

/** Today in the plant time zone as YYYY-MM-DD. */
export function todayPlant(): string {
  return isoDayFmt.format(new Date());
}

/** Adds days to a YYYY-MM-DD calendar date. */
export function addDays(isoDay: string, days: number): string {
  const [y, m, d] = isoDay.split('-').map(Number);
  const date = new Date(Date.UTC(y, m - 1, d + days));
  return date.toISOString().slice(0, 10);
}

/** Duration between two instants (end defaults to now): "2 h 05 min". */
export function fmtDuration(start: string | null | undefined, end?: string | null): string {
  const s = toDate(start);
  if (!s) return DASH;
  const e = toDate(end ?? null) ?? new Date();
  const minutes = Math.max(0, Math.round((e.getTime() - s.getTime()) / 60000));
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m} min`;
  return `${h} h ${String(m).padStart(2, '0')} min`;
}

/** "hace 3 min" style age of an instant. */
export function fmtAge(value: string | null | undefined): string {
  const d = toDate(value);
  if (!d) return 'sin lecturas';
  const seconds = Math.max(0, Math.round((Date.now() - d.getTime()) / 1000));
  if (seconds < 60) return `hace ${seconds} s`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `hace ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `hace ${hours} h`;
  return `hace ${Math.round(hours / 24)} días`;
}

export function fmtInt(value: number | null | undefined): string {
  return isNum(value) ? intFmt.format(value) : DASH;
}

/** Quantities with up to 3 decimals (kg, L). */
export function fmtQty(value: number | null | undefined): string {
  return isNum(value) ? qtyFmt.format(value) : DASH;
}

export function fmtDec1(value: number | null | undefined): string {
  return isNum(value) ? dec1Fmt.format(value) : DASH;
}

/** Percentage already expressed as 0..100, with 1 decimal: "82,4 %" (non-breaking space). */
export function fmtPct(value: number | null | undefined): string {
  return isNum(value) ? `${dec1Fmt.format(value)}\u00a0%` : DASH;
}

export function fmtCop(value: number | null | undefined): string {
  return isNum(value) ? copFmt.format(value) : DASH;
}

/** Clamp a percentage for progress bars. */
export function clampPct(value: number | null | undefined): number {
  if (!isNum(value)) return 0;
  return Math.min(100, Math.max(0, value));
}
