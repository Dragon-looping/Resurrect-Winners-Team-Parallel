/** The scripted demo happens on this date; live orders need a date that is still ahead. */
const DEMO_ARRIVAL_DATE = '2026-11-27';
const LIVE_LEAD_DAYS = 5;

export function defaultArrivalDate(mode: 'fixture' | 'live', now: Date = new Date()): string {
  if (mode === 'fixture') return DEMO_ARRIVAL_DATE;
  const arrival = new Date(now.getFullYear(), now.getMonth(), now.getDate() + LIVE_LEAD_DAYS, 12);
  const pad = (value: number) => String(value).padStart(2, '0');
  return `${arrival.getFullYear()}-${pad(arrival.getMonth() + 1)}-${pad(arrival.getDate())}`;
}
