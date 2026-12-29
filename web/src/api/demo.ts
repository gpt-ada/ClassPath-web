// Sample responses so the UI works without the backend (?demo in the URL or
// VITE_DEMO_MODE=true). Built from real ClassPath results for Fall 2026; the
// interpreter here is a simple keyword parser, not the real LLM.

import { TERM_DATES } from "../lib/dates";
import { ApiError, type Constraints, type Day, type MeetingDetail, type PlanResult, type PlannedSchedule, type PrereqHelp } from "./types";

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const DAYS: Record<string, Day> = {
  monday: "Mon", tuesday: "Tue", wednesday: "Wed", thursday: "Thu", friday: "Fri",
  mondays: "Mon", tuesdays: "Tue", wednesdays: "Wed", thursdays: "Thu", fridays: "Fri",
};

type Slot = { days: Day[]; start: string; end: string };

/**
 * Sample sections. The first section of each course is the real Fall 2026
 * meeting time from a ClassPath run; the extra sections are made up so the demo
 * can show days to avoid working. STAT 21300 and CSCI 26000 have only one
 * section, so avoiding Tuesdays or Thursdays shows the "best fit" warning.
 */
const KNOWN: Record<string, { credits: number; sections: Slot[] }> = {
  "CSCI 23500": { credits: 3, sections: [{ days: ["Tue", "Thu"], start: "08:30", end: "09:45" }, { days: ["Mon", "Wed"], start: "10:00", end: "11:15" }] },
  "MATH 15500": { credits: 4, sections: [{ days: ["Tue", "Thu"], start: "11:00", end: "12:50" }, { days: ["Mon", "Wed"], start: "13:00", end: "14:50" }] },
  "STAT 21300": { credits: 3, sections: [{ days: ["Tue", "Thu"], start: "17:30", end: "18:45" }] },
  "CSCI 26000": { credits: 3, sections: [{ days: ["Tue", "Thu"], start: "19:00", end: "20:15" }] },
  "CSCI 33500": { credits: 3, sections: [{ days: ["Tue", "Thu"], start: "14:30", end: "15:45" }] },
  "CSCI 35000": { credits: 3, sections: [{ days: ["Mon", "Wed"], start: "10:00", end: "11:15" }] },
};
const FALLBACK_SECTIONS: Slot[] = [
  { days: ["Mon", "Wed"], start: "15:30", end: "16:45" },
  { days: ["Tue", "Thu"], start: "14:00", end: "15:15" },
  { days: ["Mon", "Wed"], start: "17:30", end: "18:45" },
  { days: ["Fri"], start: "10:00", end: "12:30" },
];

/** Real prerequisite rule from the Fall 2026 catalog. */
const PREREQS: Record<string, { courses: string[]; grade: string | null }> = {
  "CSCI 23500": { courses: ["CSCI 13500", "CSCI 15000", "MATH 15000"], grade: "C" },
  "CSCI 35000": { courses: ["CSCI 33500", "STAT 21300"], grade: null },
};

const join = (items: string[]) => (items.length === 1 ? items[0] : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`);

/** Same wording as the backend's missing_prerequisites(). */
function prereqHelp(course: string, completed: string[]): PrereqHelp | null {
  const rule = PREREQS[course];
  const missing = rule ? rule.courses.filter((c) => !completed.includes(c)) : [];
  if (!rule || !missing.length) return null;
  const them = missing.length === 1 ? "it" : "them";
  return { course, missing, choices: [], grade: rule.grade,
    message: `${course} requires ${join(missing)}${rule.grade ? ` (${rule.grade} or better)` : ""}. If you've taken ${them}, add ${them} as completed.` };
}

const toMin = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));
const overlaps = (a: Slot, b: Slot) => a.days.some((d) => b.days.includes(d)) && toMin(a.start) < toMin(b.end) && toMin(b.start) < toMin(a.end);

/** Like the real planners: prefer sections off avoided days, never double-book. */
export function pickSection(options: Slot[], chosen: Slot[], avoid: Day[]): Slot {
  const free = options.filter((o) => !chosen.some((c) => overlaps(o, c)));
  const pool = free.length ? free : options;
  return pool.find((o) => !o.days.some((d) => avoid.includes(d))) ?? pool[0];
}

export function parseDemoMessage(message: string): Constraints {
  const text = message.replace(/[–—]/g, "-");
  const year = text.match(/20\d\d/)?.[0] ?? "2026";
  const season = /spring/i.test(text) ? "spring" : "fall";
  // Same phrasings the backend's credit_range_from_text() accepts.
  const range = text.match(/between\s+(\d{1,2})\s+(?:and|&)\s+(\d{1,2})\s*credits?/i)
    ?? text.match(/(\d{1,2})\s*(?:-|to)\s*(\d{1,2})\s*credits?/i);
  const exact = text.match(/exactly\s+(\d{1,2})\s*credits?/i);
  const credits = range ?? (exact ? [exact[0], exact[1], exact[1]] : null);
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
    // "CSCI 135" is Hunter shorthand for "CSCI 13500".
    const codes = [...sentence.matchAll(/\b([A-Z]{3,4})\s?(\d{3})(\d{2})?\b/g)].map((m) => `${m[1]} ${m[2]}${m[3] ?? "00"}`);
    if (!codes.length) continue;
    const bucket = /complet|finish|took|passed/i.test(sentence) ? constraints.completed
      : /also|would|optional|interested|maybe/i.test(sentence) ? constraints.optional
      : constraints.required;
    bucket.push(...codes.filter((c) => !bucket.includes(c)));
  }
  // "No Tuesdays or Thursdays", "avoid Mondays and Fridays", "not on Fridays"
  for (const match of text.matchAll(/\b(?:no|avoid|not on)\b([^.;!?]*)/gi)) {
    for (const word of match[1].toLowerCase().split(/[^a-z]+/)) {
      const day = DAYS[word];
      if (day && !constraints.prefs.avoid_days.includes(day)) constraints.prefs.avoid_days.push(day);
    }
  }
  // The live app finds courses for an interest with semantic search; the demo
  // only knows one keyword so the flow can be tried.
  if (/artificial intelligence|\bAI\b|machine learning/i.test(text) && !constraints.optional.includes("CSCI 35000")) {
    constraints.optional.push("CSCI 35000");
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
  const requested = [...constraints.required, ...constraints.optional];
  const creditsOf = (c: string) => KNOWN[c]?.credits ?? 3;

  // Like the backend: the credit check runs before either planner.
  const possible = requested.reduce((sum, c) => sum + creditsOf(c), 0);
  if (possible < constraints.min_credits) {
    const message = `The courses you listed add up to at most ${possible} credits, but you asked for at least ${constraints.min_credits}. Add more optional courses or lower your minimum credits.`;
    return {
      constraints, csp: { schedules: [] }, rl: { schedules: [] },
      summary: { status: "infeasible", headline: "This request can't be scheduled as written.", csp: message, rl: message, prereqs: [] },
    };
  }

  const prereqs = requested.map((c) => prereqHelp(c, constraints.completed)).filter((p): p is PrereqHelp => !!p);
  const blocked = prereqs.map((p) => p.course);
  const names = join(blocked);
  if (constraints.required.some((c) => blocked.includes(c))) {
    return {
      constraints, csp: { schedules: [] }, rl: { schedules: [] },
      summary: { status: "none", headline: `You're missing prerequisites for ${names}.`,
        csp: prereqs.map((p) => p.message).join(" "), rl: `Couldn't add ${names} for the same reason.`, prereqs },
    };
  }

  const courses = requested.filter((c) => !blocked.includes(c));
  const details: MeetingDetail[] = [];
  const chosen: Slot[] = [];
  let credits = 0;
  courses.forEach((course, i) => {
    const known = KNOWN[course];
    const options = known?.sections ?? [FALLBACK_SECTIONS[i % FALLBACK_SECTIONS.length], ...FALLBACK_SECTIONS];
    const slot = pickSection(options, chosen, constraints.prefs.avoid_days);
    chosen.push(slot);
    credits += creditsOf(course);
    details.push({
      course_id: course, section_id: `${course.replace(" ", "")}-0${options.indexOf(slot) + 1}`, component: "lecture", schedule_type: "scheduled",
      meetings: [{ ...slot, ...demoDates(constraints.term) }],
    });
  });

  if (credits < constraints.min_credits) {
    // Dropping courses with missing prerequisites left too few credits.
    return {
      constraints, csp: { schedules: [] }, rl: { schedules: [] },
      summary: prereqs.length
        ? { status: "none", headline: `You're missing prerequisites for ${names}.`,
            csp: prereqs.map((p) => p.message).join(" "), rl: `Couldn't add ${names} for the same reason.`, prereqs }
        : { status: "none", headline: "Neither planner found a schedule.", csp: "No combination of sections fits your credit range.", rl: "Didn't find a schedule.", prereqs },
    };
  }

  const schedule: PlannedSchedule = { credits, meeting_details: details, evaluation: { validation: { status: "valid" } } };
  const leftOut = blocked.length ? ` It left out ${names} because of missing prerequisites.` : "";
  const cspText = `Found 1 schedule. The best one has ${credits} credits.${leftOut}`;
  // Mirrors the real behavior: RL handles small requests but dead-ends on tight ones.
  const rlSucceeds = courses.length <= 2;
  return {
    constraints,
    csp: { schedules: [schedule] },
    rl: { schedules: rlSucceeds ? [{ meeting_details: details, evaluation: schedule.evaluation }] : [] },
    summary: rlSucceeds
      ? { status: "both", headline: "Both planners found a schedule.", csp: cspText, rl: "Found 1 schedule.", prereqs }
      : { status: "csp_only", headline: "The CSP planner found a schedule; the RL planner didn't.", csp: cspText,
          rl: "Got within 2 credits of your minimum, then ran out of courses that fit. It picks one section at a time and can't undo a choice.", prereqs },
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
