// SVG presentation attributes used by Recharts do not resolve CSS variables, so the
// chart colors mirror the :root palette from styles/global.css.
export const chartColors = {
  blue: '#0b4f6c',
  accent: '#3aa6c9',
  ink: '#102b36',
  muted: '#66747a',
  dark: '#082f40',
  line: 'rgba(11, 79, 108, 0.16)',
  amber: '#c58a1a',
} as const;

export const prefersReducedMotion =
  typeof window !== 'undefined' &&
  typeof window.matchMedia === 'function' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches;
