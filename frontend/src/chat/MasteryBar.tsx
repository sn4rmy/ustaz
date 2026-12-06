import { percent } from './percent'

interface Props {
  value: number
  threshold: number
  label: string
  className?: string
}

// Probability the topic is known (BKT), with a mark at the mastery threshold.
export function MasteryBar({ value, threshold, label, className = '' }: Props) {
  const mastered = value >= threshold
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent(value)}
      aria-valuetext={`${percent(value)}%`}
      className={`relative h-1.5 w-full rounded-full bg-surface-muted ${className}`}
    >
      <div
        className={`mastery-fill h-full origin-left rounded-full ${mastered ? 'bg-success' : 'bg-primary'}`}
        style={{ width: `${percent(value)}%` }}
      />
      <span
        aria-hidden="true"
        className="absolute -top-0.5 h-2.5 w-0.5 rounded-full bg-text/50"
        style={{ left: `${percent(threshold)}%` }}
      />
    </div>
  )
}
