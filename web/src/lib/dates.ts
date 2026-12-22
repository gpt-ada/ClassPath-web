import type { Day, MeetingDetail } from "../api/types";

/** Used until a result arrives with real section dates. */
export const TERM_DATES: Record<string, { start: string; end: string }> = {
  "2026-fall": { start: "2026-08-28", end: "2026-12-21" },
  "2027-spring": { start: "2027-01-28", end: "2027-05-27" },
};

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "June", "July", "Aug", "Sept", "Oct", "Nov", "Dec"];
const DAY_INDEX: Record<Day, number> = { Mon: 0, Tue: 1, Wed: 2, Thu: 3, Fri: 4, Sat: 5, Sun: 6 };

/** "2026-08-28" -> local Date at midnight (no UTC shift). */
export function parseDate(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function toIso(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

export function addDays(date: Date, days: number): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
}

/** The Monday of the week containing this date. */
export function mondayOf(date: Date): Date {
  return addDays(date, -((date.getDay() + 6) % 7));
}

export function dateOfDay(weekStart: Date, day: Day): Date {
  return addDays(weekStart, DAY_INDEX[day]);
}

export function formatShort(date: Date): string {
  return `${MONTHS[date.getMonth()]} ${date.getDate()}`;
}

/** "Aug 24 – 28, 2026", "Aug 31 – Sept 4, 2026", "Dec 28, 2026 – Jan 1, 2027" */
export function formatWeek(weekStart: Date, lastDay: Day = "Fri"): string {
  const end = dateOfDay(weekStart, lastDay);
  const y1 = weekStart.getFullYear(), y2 = end.getFullYear();
  if (y1 !== y2) return `${formatShort(weekStart)}, ${y1} – ${formatShort(end)}, ${y2}`;
  if (weekStart.getMonth() === end.getMonth()) return `${formatShort(weekStart)} – ${end.getDate()}, ${y2}`;
  return `${formatShort(weekStart)} – ${formatShort(end)}, ${y2}`;
}

/** First and last class dates: from the schedule's sections when known, else the term table. */
export function termRange(term: string | null, details: MeetingDetail[]): { start: Date; end: Date } | null {
  const starts: string[] = [], ends: string[] = [];
  for (const d of details) for (const m of d.meetings) {
    if (m.start_date) starts.push(m.start_date);
    if (m.end_date) ends.push(m.end_date);
  }
  if (starts.length && ends.length) return { start: parseDate(starts.sort()[0]), end: parseDate(ends.sort().at(-1)!) };
  const known = term ? TERM_DATES[term] : undefined;
  return known ? { start: parseDate(known.start), end: parseDate(known.end) } : null;
}

/** Whether a meeting with these (optional) dates happens on this calendar day. */
export function meetsOn(date: Date, startDate?: string | null, endDate?: string | null): boolean {
  const iso = toIso(date);
  return (!startDate || iso >= startDate) && (!endDate || iso <= endDate);
}

/** Monday of the first week in which any block actually meets. */
export function firstClassWeek(blocks: { day: Day; startDate: string | null }[], range: { start: Date } | null): Date | null {
  let best: Date | null = null;
  for (const b of blocks) {
    let date = b.startDate ? parseDate(b.startDate) : range?.start;
    if (!date) continue;
    if (range && date < range.start) date = range.start;
    while ((date.getDay() + 6) % 7 !== DAY_INDEX[b.day]) date = addDays(date, 1);
    if (!best || date < best) best = date;
  }
  return best ? mondayOf(best) : null;
}

/** How many class meetings fall in the week starting on this Monday. */
export function meetingsInWeek(
  blocks: { day: Day; startDate: string | null; endDate: string | null }[],
  weekStart: Date, range: { start: Date; end: Date } | null,
): number {
  return blocks.filter((b) => {
    const date = dateOfDay(weekStart, b.day);
    if (range && (date < range.start || date > range.end)) return false;
    return meetsOn(date, b.startDate, b.endDate);
  }).length;
}
