import { useState, type ReactNode } from "react";
import type { Day, Planner } from "../api/types";
import { avoidedDayClasses, buildBlocks, listDays, summarize } from "../lib/calendar";
import { addDays, firstClassWeek, formatShort, formatWeek, meetingsInWeek, mondayOf, termRange, toIso } from "../lib/dates";
import type { ChatState } from "../state/chat";
import { Calendar } from "./Calendar";

interface Props {
  state: ChatState;
  term: string;
  avoidDays: Day[];
  onSelectPlanner: (p: Planner) => void;
  onSelectResult: (i: number) => void;
  onEditRequest: () => void;
  /** Add missing prerequisites as completed and plan again. */
  onAddCompleted: (courses: string[]) => void;
}

const PLANNER_NAMES: Record<Planner, string> = { csp: "CSP", rl: "RL" };

const WEEK_MS = 7 * 24 * 3600 * 1000;

export function SchedulePanel({ state, term, avoidDays, onSelectPlanner, onSelectResult, onEditRequest, onAddCompleted }: Props) {
  const { result, planner, resultIndex, phase } = state;
  const schedules = result ? result[planner].schedules : [];
  const current = schedules[resultIndex];
  const summary = result ? summarize(result) : null;
  const other: Planner = planner === "csp" ? "rl" : "csp";

  // Week shown on the calendar. Starts at the first week of classes and resets
  // when the term (or its dates) change.
  const range = termRange(term, current?.meeting_details ?? []);
  const { blocks } = buildBlocks(current?.meeting_details ?? []);
  const firstWeek = range ? mondayOf(range.start) : null;
  const lastWeek = range ? mondayOf(range.end) : null;
  const openingWeek = firstClassWeek(blocks, range) ?? firstWeek; // first week that has classes
  const anchor = openingWeek ? toIso(openingWeek) + ":" + planner + resultIndex : null;
  const [week, setWeek] = useState<{ anchor: string | null; start: Date | null }>({ anchor: null, start: null });
  const weekStart = week.anchor === anchor && week.start ? week.start : openingWeek;
  const moveWeek = (delta: number) => weekStart && setWeek({ anchor, start: addDays(weekStart, delta * 7) });
  const weekNumber = weekStart && firstWeek ? Math.round((weekStart.getTime() - firstWeek.getTime()) / WEEK_MS) + 1 : 0;
  const weekCount = firstWeek && lastWeek ? Math.round((lastWeek.getTime() - firstWeek.getTime()) / WEEK_MS) + 1 : 0;

  let overlay: ReactNode = null;
  if (phase === "interpreting") {
    overlay = <CalendarMessage title="Reading your request…" body="ClassPath is pulling out your term, credits, and courses." />;
  } else if (phase === "confirming") {
    overlay = <CalendarMessage title="Almost ready" body="Confirm your details in the chat and ClassPath will build your schedules." />;
  } else if (phase === "planning") {
    overlay = <CalendarMessage title="Building your schedules…" body="This usually takes a few seconds. The first request after a while can take up to a minute." spinner />;
  } else if (result && summary?.status === "infeasible") {
    overlay = <CalendarMessage tone="warn" title="This request can't be scheduled" body={summary.csp} action={{ label: "Edit request", onClick: onEditRequest }} />;
  } else if (result && !current && summary?.status === "none" && summary.prereqs?.length) {
    const missing = [...new Set(summary.prereqs.flatMap((p) => p.missing))];
    overlay = (
      <CalendarMessage
        tone="warn"
        title={summary.headline}
        body={summary.prereqs.map((p) => p.message).join(" ")}
        action={missing.length ? { label: "I've taken these", onClick: () => onAddCompleted(missing) } : { label: "Edit request", onClick: onEditRequest }}
      />
    );
  } else if (result && !current) {
    const otherHas = result[other].schedules.length > 0;
    overlay = (
      <CalendarMessage
        tone="warn"
        title={`The ${PLANNER_NAMES[planner]} planner couldn't finish a schedule`}
        body={summary ? summary[planner] : ""}
        action={otherHas ? { label: `View the ${PLANNER_NAMES[other]} schedule`, onClick: () => onSelectPlanner(other) } : { label: "Edit request", onClick: onEditRequest }}
      />
    );
  } else if (current && weekStart && blocks.length && meetingsInWeek(blocks, weekStart, range) === 0) {
    const body = range && openingWeek && weekStart < openingWeek ? `Classes start ${formatShort(range.start)}.`
      : range && lastWeek && weekStart >= lastWeek ? `Classes end ${formatShort(range.end)}.`
      : "None of your classes meet this week.";
    overlay = <CalendarMessage title="No classes this week" body={body} action={openingWeek ? { label: "Go to the first week of classes", onClick: () => setWeek({ anchor, start: openingWeek }) } : undefined} />;
  } else if (!result) {
    overlay = <CalendarMessage title="Your schedule will appear here" body="Tell ClassPath what you need in the chat, and your best schedule will show up on this calendar." />;
  }

  const validity = current?.evaluation?.validation?.status;
  const avoided = current ? avoidedDayClasses(current.meeting_details ?? [], avoidDays) : null;
  return (
    <section className="schedule-panel" aria-label="Schedule results">
      <div className="toolbar">
        <div className="result-switch" aria-label="Results">
          {current ? (
            <>
              <button aria-label="Previous result" disabled={resultIndex === 0} onClick={() => onSelectResult(resultIndex - 1)}><Chevron dir="left" small /></button>
              <span className="result-label">Result {resultIndex + 1} of {schedules.length}</span>
              <button aria-label="Next result" disabled={resultIndex >= schedules.length - 1} onClick={() => onSelectResult(resultIndex + 1)}><Chevron dir="right" small /></button>
              {current.credits !== undefined && <span className="result-meta">{current.credits} credits</span>}
              {validity && <span className={`validity ${validity}`}>{validity === "valid" ? "Valid" : validity === "invalid" ? "Has issues" : "Needs review"}</span>}
            </>
          ) : (
            <span className="result-label muted">{result ? `No ${PLANNER_NAMES[planner]} schedule` : "No schedule yet"}</span>
          )}
        </div>
        <div className="planner-toggle" role="group" aria-label="Planner">
          {(["csp", "rl"] as Planner[]).map((p) => (
            <button key={p} className={p === planner ? "on" : ""} aria-pressed={p === planner} onClick={() => onSelectPlanner(p)}>
              {PLANNER_NAMES[p]}
              {result && <span className={`toggle-dot ${result[p].schedules.length ? "ok" : "warn"}`} aria-hidden="true" />}
            </button>
          ))}
        </div>
      </div>

      {avoided && avoided.days.length > 0 && !overlay && (
        <div className="avoid-banner" role="note">
          <WarnIcon small />
          <p>
            <strong>This schedule has classes on {listDays(avoided.days)}</strong>, which you asked to avoid
            ({avoided.courses.join(", ")}). Days to avoid are a preference, so ClassPath showed the best fit it found.
          </p>
          <button className="btn secondary small" onClick={onEditRequest}>Edit request</button>
        </div>
      )}

      <div className="calendar-wrap">
        <Calendar details={current?.meeting_details ?? []} avoidDays={avoidDays} weekStart={weekStart} range={range} />
        {overlay && <div className="calendar-overlay">{overlay}</div>}
      </div>

      {weekStart && (
        <nav className="week-nav" aria-label="Week">
          <button aria-label="Previous week" disabled={!firstWeek || weekStart <= firstWeek} onClick={() => moveWeek(-1)}><Chevron dir="left" /></button>
          <div className="week-label">
            <span>{formatWeek(weekStart)}</span>
            <span className="week-count">Week {weekNumber} of {weekCount}</span>
          </div>
          <button aria-label="Next week" disabled={!lastWeek || weekStart >= lastWeek} onClick={() => moveWeek(1)}><Chevron dir="right" /></button>
        </nav>
      )}
    </section>
  );
}

interface MessageProps {
  title: string;
  body: string;
  tone?: "neutral" | "warn";
  spinner?: boolean;
  action?: { label: string; onClick: () => void };
}

function CalendarMessage({ title, body, tone = "neutral", spinner, action }: MessageProps) {
  return (
    <div className={`calendar-message ${tone}`} role="status">
      {spinner ? <span className="spinner" aria-hidden="true" /> : tone === "warn" ? <WarnIcon /> : <CalendarIcon />}
      <div className="cm-title">{title}</div>
      <p className="cm-body">{body}</p>
      {action && <button className="btn primary" onClick={action.onClick}>{action.label}</button>}
    </div>
  );
}

function Chevron({ dir, small }: { dir: "left" | "right"; small?: boolean }) {
  const size = small ? 16 : 22;
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d={dir === "left" ? "M15 18l-6-6 6-6" : "M9 18l6-6-6-6"} stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

function CalendarIcon() {
  return <svg width="36" height="36" viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3" stroke="#8A90AB" strokeWidth="1.6" /><path d="M3 10h18M8 3v4M16 3v4" stroke="#8A90AB" strokeWidth="1.6" strokeLinecap="round" /></svg>;
}

function WarnIcon({ small }: { small?: boolean }) {
  const size = small ? 20 : 36;
  return <svg width={size} height={size} style={{ flexShrink: 0 }} viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.5L2.8 19.5h18.4L12 3.5z" fill="#FFF3DA" stroke="#D98A00" strokeWidth="1.6" strokeLinejoin="round" /><path d="M12 10v4.5" stroke="#D98A00" strokeWidth="1.8" strokeLinecap="round" /><circle cx="12" cy="17" r="1" fill="#D98A00" /></svg>;
}
