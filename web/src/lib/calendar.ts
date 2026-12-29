import type { Day, MeetingDetail, PlanResult, Planner, Summary } from "../api/types";

export const WEEKDAYS: Day[] = ["Mon", "Tue", "Wed", "Thu", "Fri"];

export const COURSE_COLORS = [
  { bg: "#E4E8FF", accent: "#3446D4" },
  { bg: "#DDF4E8", accent: "#1F9D61" },
  { bg: "#FFF0D4", accent: "#D98A00" },
  { bg: "#FCE3F0", accent: "#C2367F" },
  { bg: "#E1F3F8", accent: "#1C8AA8" },
  { bg: "#EFE6FB", accent: "#7A4CC2" },
];

export interface Block {
  key: string;
  courseId: string;
  component: string;
  day: Day;
  start: number; // minutes after midnight
  end: number;
  startDate: string | null;
  endDate: string | null;
  color: (typeof COURSE_COLORS)[number];
}

export function toMinutes(time: string): number {
  const [h, m] = time.split(":").map(Number);
  return h * 60 + m;
}

export function formatTime(minutes: number): string {
  const h = Math.floor(minutes / 60), m = minutes % 60;
  const suffix = h >= 12 ? "PM" : "AM";
  return `${h % 12 || 12}${m ? ":" + String(m).padStart(2, "0") : ""} ${suffix}`;
}

/** "8:30–9:45 AM", or "11 AM–12:50 PM" when the range crosses noon. */
export function formatRange(start: number, end: number): string {
  const a = formatTime(start), b = formatTime(end);
  const sameHalf = (start < 720) === (end < 720);
  return sameHalf ? `${a.replace(/ (AM|PM)$/, "")}–${b}` : `${a}–${b}`;
}

export function formatTerm(term: string): string {
  const [year, season] = term.split("-");
  return season ? `${season[0].toUpperCase()}${season.slice(1)} ${year}` : term;
}

export function capitalize(text: string): string {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

/** Same course always gets the same color within one result. */
export function colorMap(details: MeetingDetail[]) {
  const map = new Map<string, (typeof COURSE_COLORS)[number]>();
  for (const d of details) if (!map.has(d.course_id)) map.set(d.course_id, COURSE_COLORS[map.size % COURSE_COLORS.length]);
  return map;
}

export function buildBlocks(details: MeetingDetail[]): { blocks: Block[]; unscheduled: MeetingDetail[] } {
  const colors = colorMap(details);
  const blocks: Block[] = [];
  const unscheduled: MeetingDetail[] = [];
  for (const d of details) {
    const timed = d.meetings.filter((m) => m.start && m.end && m.days?.length);
    if (d.schedule_type !== "scheduled" || !timed.length) {
      unscheduled.push(d);
      continue;
    }
    timed.forEach((m, i) => {
      for (const day of m.days!) {
        blocks.push({
          key: `${d.section_id}-${i}-${day}`, courseId: d.course_id, component: capitalize(d.component ?? "Class"),
          day, start: toMinutes(m.start!), end: toMinutes(m.end!), color: colors.get(d.course_id)!,
          startDate: m.start_date ?? null, endDate: m.end_date ?? null,
        });
      }
    });
  }
  return { blocks, unscheduled };
}

/** Hours shown on the grid: 8 AM–10 PM, widened if a class falls outside. */
export function hourRange(blocks: Block[]): { first: number; last: number } {
  let first = 8, last = 22;
  for (const b of blocks) {
    first = Math.min(first, Math.floor(b.start / 60));
    last = Math.max(last, Math.ceil(b.end / 60));
  }
  return { first, last };
}

/** Weekend columns appear only when a class meets then. */
export function visibleDays(blocks: Block[]): Day[] {
  const days = [...WEEKDAYS];
  for (const extra of ["Sat", "Sun"] as Day[]) if (blocks.some((b) => b.day === extra)) days.push(extra);
  return days;
}

/** Use the backend summary when present; otherwise derive a basic one. */
export function summarize(result: PlanResult): Summary {
  if (result.summary) return result.summary;
  const csp = result.csp.schedules.length, rl = result.rl.schedules.length;
  const status = csp && rl ? "both" : csp ? "csp_only" : rl ? "rl_only" : "none";
  const headline = {
    both: "Both planners found a schedule.",
    csp_only: "The CSP planner found a schedule; the RL planner didn't.",
    rl_only: "The RL planner found a schedule; the CSP planner didn't.",
    none: "Neither planner found a schedule.",
  }[status];
  const line = (n: number) => (n ? `Found ${n} schedule${n === 1 ? "" : "s"}.` : "Didn't find a schedule.");
  return { status, headline, csp: line(csp), rl: line(rl) };
}

export function firstPlannerWithResults(result: PlanResult): Planner {
  return result.csp.schedules.length || !result.rl.schedules.length ? "csp" : "rl";
}

export const DAY_PLURALS: Record<Day, string> = {
  Mon: "Mondays", Tue: "Tuesdays", Wed: "Wednesdays", Thu: "Thursdays", Fri: "Fridays", Sat: "Saturdays", Sun: "Sundays",
};

/** "Tuesdays", "Tuesdays and Thursdays", "Mondays, Tuesdays and Fridays" */
export function listDays(days: Day[]): string {
  const names = days.map((d) => DAY_PLURALS[d]);
  return names.length <= 1 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

/**
 * Classes that meet on days the student asked to avoid. The planners treat
 * avoid_days as a preference (a scoring penalty), so a schedule can still use
 * those days when nothing better fits; the UI must say so.
 */
export function avoidedDayClasses(details: MeetingDetail[], avoidDays: Day[]): { courses: string[]; days: Day[] } {
  const courses = new Set<string>(), days = new Set<Day>();
  for (const d of details) for (const m of d.meetings) for (const day of m.days ?? []) {
    if (avoidDays.includes(day)) { courses.add(d.course_id); days.add(day); }
  }
  const order: Day[] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  return { courses: [...courses], days: order.filter((d) => days.has(d)) };
}
