// Shapes returned by the ClassPath FastAPI backend (app/api.py).

export type Day = "Mon" | "Tue" | "Wed" | "Thu" | "Fri" | "Sat" | "Sun";

export interface SchedulingPreferences {
  earliest_start: string | null; // "HH:MM"
  latest_end: string | null; // "HH:MM"
  avoid_days: Day[];
}

/** Returned by POST /interpret and sent back to POST /plan (possibly edited). */
export interface Constraints {
  term: string; // e.g. "2026-fall"
  required: string[];
  optional: string[];
  completed: string[];
  min_credits: number;
  max_credits: number;
  prefs: SchedulingPreferences;
}

export interface Meeting {
  days: Day[] | null;
  start: string | null; // "HH:MM"
  end: string | null;
  start_date?: string | null; // first class, "YYYY-MM-DD"
  end_date?: string | null; // last class
}

export interface MeetingDetail {
  course_id: string;
  section_id: string;
  component: string | null; // lecture, lab, recitation...
  schedule_type: string; // scheduled | asynchronous | unknown
  meetings: Meeting[];
}

export interface PlannedSchedule {
  credits?: number; // CSP schedules include this; RL schedules do not
  meeting_details?: MeetingDetail[];
  evaluation?: { validation?: { status?: string } };
}

export type SummaryStatus = "both" | "csp_only" | "rl_only" | "none" | "infeasible";

/** A course left out because prerequisites are missing (summary.prereqs). */
export interface PrereqHelp {
  course: string;
  missing: string[]; // courses the student can add as completed
  choices: string[][]; // "one of" groups for OR rules
  grade: string | null; // minimum grade, e.g. "C"
  message: string;
}

export interface Summary {
  status: SummaryStatus;
  headline: string;
  csp: string;
  rl: string;
  prereqs?: PrereqHelp[];
}

export interface PlanResult {
  constraints: Constraints;
  csp: { schedules: PlannedSchedule[] };
  rl: { schedules: PlannedSchedule[] };
  timing_seconds?: Record<string, number>;
  summary?: Summary; // present once the summary patch is merged
}

export type Planner = "csp" | "rl";

/** An API failure, classified for the UI. */
export class ApiError extends Error {
  constructor(
    message: string,
    /** needs_info: the request is missing something (HTTP 422). unavailable: 503 or no connection. */
    public kind: "needs_info" | "unavailable",
  ) {
    super(message);
  }
}
