import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
export function timestamp(value: string | null | undefined) {
  if (!value) return 'Not available';
  const date = new Date(value);
  return Number.isNaN(date.valueOf())
    ? 'Not available'
    : new Intl.DateTimeFormat(undefined, {
        dateStyle: 'medium',
        timeStyle: 'medium',
      }).format(date);
}
export function ms(value: number | null | undefined) {
  return value == null || !Number.isFinite(value)
    ? '—'
    : `${value.toLocaleString(undefined, { maximumFractionDigits: 1 })} ms`;
}
export function percent(value: number | null | undefined) {
  return value == null || !Number.isFinite(value)
    ? '—'
    : `${value.toFixed(2)}%`;
}
export function duration(start: string, end: string) {
  const seconds = (Date.parse(end) - Date.parse(start)) / 1000;
  return Number.isFinite(seconds) && seconds >= 0
    ? `${seconds.toFixed(2)} s`
    : 'Not available';
}
export function defaultRange() {
  const end = new Date();
  return {
    start_at: new Date(end.getTime() - 7 * 86400000).toISOString(),
    end_at: end.toISOString(),
  };
}
