import type { ReactNode } from "react";
import type { Day, Planner } from "../api/types";
import { summarize } from "../lib/calendar";
import type { ChatState } from "../state/chat";
import { Calendar } from "./Calendar";

interface Props {
  state: ChatState;
  avoidDays: Day[];
  onSelectPlanner: (p: Planner) => void;
  onSelectResult: (i: number) => void;
  onEditRequest: () => void;
}

const PLANNER_NAMES: Record<Planner, string> = { csp: "CSP", rl: "RL" };

export function SchedulePanel({ state, avoidDays, onSelectPlanner, onSelectResult, onEditRequest }: Props) {
  const { result, planner, resultIndex, phase } = state;
  const schedules = result ? result[planner].schedules : [];
  const current = schedules[resultIndex];
  const summary = result ? summarize(result) : null;
  const other: Planner = planner === "csp" ? "rl" : "csp";

  let overlay: ReactNode = null;
  if (phase === "interpreting") {
    overlay = <CalendarMessage title="Reading your request…" body="ClassPath is pulling out your term, credits, and courses." />;
  } else if (phase === "confirming") {
    overlay = <CalendarMessage title="Almost ready" body="Confirm your details in the chat and ClassPath will build your schedules." />;
  } else if (phase === "planning") {
    overlay = <CalendarMessage title="Building your schedules…" body="This usually takes a few seconds. The first request after a while can take up to a minute." spinner />;
  } else if (result && summary?.status === "infeasible") {
    overlay = <CalendarMessage tone="warn" title="This request can't be scheduled" body={summary.csp} action={{ label: "Edit request", onClick: onEditRequest }} />;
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
  } else if (!result) {
    overlay = <CalendarMessage title="Your schedule will appear here" body="Tell ClassPath what you need in the chat, and your best schedule will show up on this calendar." />;
  }

  const validity = current?.evaluation?.validation?.status;
  return (
    <section className="schedule-panel" aria-label="Schedule results">
      <div className="toolbar">
        <div className="planner-toggle" role="group" aria-label="Planner">
          {(["csp", "rl"] as Planner[]).map((p) => (
            <button key={p} className={p === planner ? "on" : ""} aria-pressed={p === planner} onClick={() => onSelectPlanner(p)}>
              {PLANNER_NAMES[p]}
              {result && <span className={`toggle-dot ${result[p].schedules.length ? "ok" : "warn"}`} aria-hidden="true" />}
            </button>
          ))}
        </div>
      </div>

      <div className="calendar-wrap">
        <Calendar details={current?.meeting_details ?? []} avoidDays={avoidDays} />
        {overlay && <div className="calendar-overlay">{overlay}</div>}
      </div>

      <nav className="result-nav" aria-label="Results">
        <button aria-label="Previous result" disabled={!current || resultIndex === 0} onClick={() => onSelectResult(resultIndex - 1)}><Chevron dir="left" /></button>
        <div className="result-label">
          {current ? (
            <>
              <span>Result {resultIndex + 1} of {schedules.length}</span>
              <span className="result-meta">
                {current.credits !== undefined && `${current.credits} credits`}
                {validity && <span className={`validity ${validity}`}>{validity === "valid" ? "Valid" : validity === "invalid" ? "Has issues" : "Needs review"}</span>}
              </span>
            </>
          ) : (
            <span className="muted">{result ? `No ${PLANNER_NAMES[planner]} schedule` : "No schedule yet"}</span>
          )}
        </div>
        <button aria-label="Next result" disabled={!current || resultIndex >= schedules.length - 1} onClick={() => onSelectResult(resultIndex + 1)}><Chevron dir="right" /></button>
      </nav>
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

function Chevron({ dir }: { dir: "left" | "right" }) {
  return <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d={dir === "left" ? "M15 18l-6-6 6-6" : "M9 18l6-6-6-6"} stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

function CalendarIcon() {
  return <svg width="36" height="36" viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3" stroke="#8A90AB" strokeWidth="1.6" /><path d="M3 10h18M8 3v4M16 3v4" stroke="#8A90AB" strokeWidth="1.6" strokeLinecap="round" /></svg>;
}

function WarnIcon() {
  return <svg width="36" height="36" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.5L2.8 19.5h18.4L12 3.5z" fill="#FFF3DA" stroke="#D98A00" strokeWidth="1.6" strokeLinejoin="round" /><path d="M12 10v4.5" stroke="#D98A00" strokeWidth="1.8" strokeLinecap="round" /><circle cx="12" cy="17" r="1" fill="#D98A00" /></svg>;
}
