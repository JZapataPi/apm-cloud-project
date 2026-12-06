import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { fmtDateTime, fmtDec1, fmtInt, fmtPct } from '../../lib/format';
import { chartColors, prefersReducedMotion } from '../../lib/palette';

const animate = !prefersReducedMotion;
const axisTick = { fill: chartColors.muted, fontSize: 12 };
const tooltipStyle = { borderRadius: 6, borderColor: chartColors.line, fontSize: 13 };

function asNumber(value: unknown): number | null {
  if (typeof value === 'number') return value;
  if (typeof value === 'string' && value !== '') return Number(value);
  return null;
}

export interface OeeChartPoint {
  t: string;
  availability: number | null;
  performance: number | null;
  quality: number | null;
  oee: number | null;
}

/** OEE and its factors (A, P, Q) over time, all in % (0..100). */
export function OeeChart({
  data,
  tickFormatter,
  height = 280,
}: {
  data: OeeChartPoint[];
  tickFormatter: (iso: string) => string;
  height?: number;
}) {
  return (
    <div className="chart" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
          <CartesianGrid stroke={chartColors.line} vertical={false} />
          <XAxis
            dataKey="t"
            tickFormatter={(v) => tickFormatter(String(v))}
            tick={axisTick}
            tickLine={false}
            axisLine={{ stroke: chartColors.line }}
            minTickGap={28}
          />
          <YAxis domain={[0, 100]} tick={axisTick} tickLine={false} axisLine={false} unit="%" width={52} />
          <Tooltip
            contentStyle={tooltipStyle}
            labelFormatter={(label) => fmtDateTime(String(label))}
            formatter={(value) => fmtPct(asNumber(value))}
          />
          <Legend iconType="plainline" wrapperStyle={{ fontSize: 13 }} />
          <Line
            type="monotone"
            dataKey="oee"
            name="OEE"
            stroke={chartColors.blue}
            strokeWidth={2.75}
            dot={false}
            connectNulls
            isAnimationActive={animate}
          />
          <Line
            type="monotone"
            dataKey="availability"
            name="Disponibilidad"
            stroke={chartColors.accent}
            strokeWidth={1.5}
            dot={false}
            connectNulls
            isAnimationActive={animate}
          />
          <Line
            type="monotone"
            dataKey="performance"
            name="Rendimiento"
            stroke={chartColors.muted}
            strokeWidth={1.5}
            strokeDasharray="5 3"
            dot={false}
            connectNulls
            isAnimationActive={animate}
          />
          <Line
            type="monotone"
            dataKey="quality"
            name="Calidad"
            stroke={chartColors.amber}
            strokeWidth={1.5}
            strokeDasharray="2 3"
            dot={false}
            connectNulls
            isAnimationActive={animate}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export interface RatePoint {
  t: string;
  rate: number | null;
}

/** Production rate (u/min) over time. */
export function RateChart({
  data,
  tickFormatter,
  height = 240,
}: {
  data: RatePoint[];
  tickFormatter: (iso: string) => string;
  height?: number;
}) {
  return (
    <div className="chart" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
          <CartesianGrid stroke={chartColors.line} vertical={false} />
          <XAxis
            dataKey="t"
            tickFormatter={(v) => tickFormatter(String(v))}
            tick={axisTick}
            tickLine={false}
            axisLine={{ stroke: chartColors.line }}
            minTickGap={28}
          />
          <YAxis tick={axisTick} tickLine={false} axisLine={false} width={52} />
          <Tooltip
            contentStyle={tooltipStyle}
            labelFormatter={(label) => fmtDateTime(String(label))}
            formatter={(value) => `${fmtDec1(asNumber(value))} u/min`}
          />
          <Line
            type="monotone"
            dataKey="rate"
            name="Tasa"
            stroke={chartColors.blue}
            strokeWidth={2.25}
            dot={false}
            connectNulls
            isAnimationActive={animate}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export interface BarSeries {
  key: string;
  name: string;
  color: string;
}

/** Grouped bars by category (recipe, day...). */
export function CategoryBarChart<T extends object>({
  data,
  categoryKey,
  series,
  valueFormatter = (v: number | null) => fmtInt(v),
  categoryFormatter,
  height = 260,
  domainMax,
}: {
  data: T[];
  categoryKey: string;
  series: BarSeries[];
  valueFormatter?: (v: number | null) => string;
  categoryFormatter?: (v: string) => string;
  height?: number;
  domainMax?: number;
}) {
  return (
    <div className="chart" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -4 }} barCategoryGap="24%">
          <CartesianGrid stroke={chartColors.line} vertical={false} />
          <XAxis
            dataKey={categoryKey}
            tick={axisTick}
            tickLine={false}
            axisLine={{ stroke: chartColors.line }}
            tickFormatter={categoryFormatter ? (v) => categoryFormatter(String(v)) : undefined}
            interval="preserveStartEnd"
          />
          <YAxis
            tick={axisTick}
            tickLine={false}
            axisLine={false}
            width={60}
            domain={domainMax !== undefined ? [0, domainMax] : undefined}
            tickFormatter={(v) => valueFormatter(asNumber(v))}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            cursor={{ fill: 'rgba(11, 79, 108, 0.06)' }}
            labelFormatter={categoryFormatter ? (label) => categoryFormatter(String(label)) : undefined}
            formatter={(value) => valueFormatter(asNumber(value))}
          />
          {series.length > 1 ? <Legend wrapperStyle={{ fontSize: 13 }} /> : null}
          {series.map((s) => (
            <Bar key={s.key} dataKey={s.key} name={s.name} fill={s.color} radius={[4, 4, 0, 0]} isAnimationActive={animate} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
