import type { BadgeTone } from '../../lib/labels';

interface StatusBadgeProps {
  label: string;
  tone?: BadgeTone;
  title?: string;
}

/** Status is always written out; color only reinforces it. */
export function StatusBadge({ label, tone = 'neutral', title }: StatusBadgeProps) {
  return (
    <span className={`badge badge--${tone}`} title={title}>
      {label}
    </span>
  );
}

export function LabelBadge({ value }: { value: { label: string; tone: BadgeTone } }) {
  return <StatusBadge label={value.label} tone={value.tone} />;
}
