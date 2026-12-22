// Sample responses so the UI works without the backend (?demo in the URL or
// VITE_DEMO_MODE=true). Built from real ClassPath results for Fall 2026; the
// interpreter here is a simple keyword parser, not the real LLM.

import { TERM_DATES } from "../lib/dates";
import { ApiError, type Constraints, type Day, type MeetingDetail, type PlanResult, type PlannedSchedule } from "./types";

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const DAYS: Record<string, Day> = {
  monday: "Mon", tuesday: "Tue", wednesday: "Wed", thursday: "Thu", friday: "Fri",
  mondays: "Mon", tuesdays: "Tue", wednesdays: "Wed", thursdays: "Thu", fridays: "Fri",
};

/** Real Fall 2026 meeting times from a ClassPath run. */
const KNOWN: Record<string, { credits: number; days: Day[]; start: string; end: string }> = {
  "CSCI 23500": { credits: 3, days: ["Tue", "Thu"], start: "08:30", end: "09:45" },
  "MATH 15500": { credits: 4, days: ["Tue", "Thu"], start: "11:00", end: "12:50" },
  "STAT 21300": { credits: 3, days: ["Tue", "Thu"], start: "17:30", end: "18:45" },
  "CSCI 26000": { credits: 3, days: ["Tue", "Thu"], start: "19:00", end: "20:15" },
};
const FALLBACK_SLOTS = [
  { days: ["Mon", "Wed"] as Day[], start: "10:00", end: "11:15" },
  { days: ["Mon", "Wed"] as Day[], start: "13:00", end: "14:15" },
  { days: ["Mon", "Wed"] as Day[], start: "15:30", end: "16:45" },
];

export function parseDemoMessage(message: string): Constraints {
  const text = message.replace(/[–—]/g, "-");
  const year = text.match(/20\d\d/)?.[0] ?? "2026";
  const season = /spring/i.test(text) ? "spring" : "fall";
  const credits = text.match(/(\d{1,2})\s*(?:-|to)\s*(\d{1,2})\s*credits?/i);
  if (!credits) {
    throw new ApiError(
      "Your request is missing: your desired credit range. Please include the semester and year, desired credit range, and requested courses or academic interests.",
      "needs_info",
    );
  }
  const constraints: Constraints = {
    term: `${year}-${season}`, required: [], optional: [], completed: [],
    min_credits: Number(credits[1]), max_credits: Number(credits[2]),
    prefs: { earliest_start: null, latest_end: null, avoid_days: [] },
  };
  // Sort course codes by the sentence they appear in.
  for (const sentence of text.split(/(?<=[.!?])\s+/)) {
    const codes = (sentence.match(/\b[A-Z]{3,4}\s?\d{5}\b/g) ?? []).map((c) => c.replace(/^([A-Z]+)\s?/, "$1 "));
    if (!codes.length) continue;
    const bucket = /complet|finish|took|passed/i.test(sentence) ? constraints.completed
      : /also|would|optional|interested|maybe/i.test(sentence) ? constraints.optional
      : constraints.required;
    bucket.push(...codes.filter((c) => !bucket.includes(c)));
  }
  for (const match of text.matchAll(/no\s+(\w+)/gi)) {
    const day = DAYS[match[1].toLowerCase()];
    if (day && !constraints.prefs.avoid_days.includes(day)) constraints.prefs.avoid_days.push(day);
  }
  if (!constraints.required.length && !constraints.optional.length) {
    throw new ApiError("Your request is missing: the courses you want. Please list course codes like CSCI 23500.", "needs_info");
  }
  return constraints;
}

export async function demoInterpret(message: string): Promise<Constraints> {
  await wait(1200);
  if (/offline/i.test(message)) throw new ApiError("I couldn't reach the scheduling service.", "unavailable");
  return parseDemoMessage(message);
}

export function buildDemoResult(constraints: Constraints): PlanResult {
  const courses = [...constraints.required, ...constraints.optional];
  let slot = 0;
  const details: MeetingDetail[] = [];
  let credits = 0;
  for (const course of courses) {
    const known = KNOWN[course] ?? { credits: 3, ...FALLBACK_SLOTS[slot++ % FALLBACK_SLOTS.length] };
    credits += known.credits;
    details.push({
      course_id: course, section_id: `${course.replace(" ", "")}-01`, component: "lecture", schedule_type: "scheduled",
      meetings: [{ days: known.days, start: known.start, end: known.end, ...demoDates(constraints.term) }],
    });
  }
  if (credits < constraints.min_credits) {
    const message = `The courses you listed add up to at most ${credits} credits, but you asked for at least ${constraints.min_credits}. Add more optional courses or lower your minimum credits.`;
    return {
      constraints, csp: { schedules: [] }, rl: { schedules: [] },
      summary: { status: "infeasible", headline: "This request can't be scheduled as written.", csp: message, rl: message },
    };
  }
  const schedule: PlannedSchedule = { credits, meeting_details: details, evaluation: { validation: { status: "valid" } } };
  // Mirrors the real behavior: RL handles small requests but dead-ends on tight ones.
  const rlSucceeds = courses.length <= 2;
  return {
    constraints,
    csp: { schedules: [schedule] },
    rl: { schedules: rlSucceeds ? [{ meeting_details: details, evaluation: schedule.evaluation }] : [] },
    summary: rlSucceeds
      ? { status: "both", headline: "Both planners found a schedule.",
          csp: `Found 1 schedule. The best one has ${credits} credits.`, rl: "Found 1 schedule." }
      : { status: "csp_only", headline: "The CSP planner found a schedule; the RL planner didn't.",
          csp: `Found 1 schedule. The best one has ${credits} credits.`,
          rl: "Got within 2 credits of your minimum, then ran out of courses that fit. It picks one section at a time and can't undo a choice." },
  };
}

function demoDates(term: string) {
  const dates = TERM_DATES[term];
  return dates ? { start_date: dates.start, end_date: dates.end } : {};
}

export async function demoPlan(constraints: Constraints): Promise<PlanResult> {
  await wait(3500);
  return buildDemoResult(constraints);
}
