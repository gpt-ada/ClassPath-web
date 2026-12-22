import { useState } from "react";
import type { Constraints, Day } from "../api/types";
import { WEEKDAYS, formatTerm } from "../lib/calendar";

const TERMS = ["2026-fall", "2027-spring"];

interface Props {
  constraints: Constraints;
  submitted: boolean;
  disabled: boolean;
  onChange: (c: Constraints) => void;
  onSubmit: (c: Constraints) => void;
}

/** What /interpret understood, shown for review before /plan runs. */
export function ConfirmCard({ constraints, submitted, disabled, onChange, onSubmit }: Props) {
  const [editing, setEditing] = useState(false);
  const c = constraints;
  const rows: [string, string[]][] = [
    ["Term", [formatTerm(c.term)]],
    ["Credits", [c.min_credits === c.max_credits ? `${c.min_credits}` : `${c.min_credits}–${c.max_credits}`]],
    ["Required", c.required],
    ["Optional", c.optional],
    ["Completed", c.completed],
    ["Avoid", c.prefs.avoid_days.map(longDay)],
    ["Times", timeWindow(c)],
  ];

  if (editing) {
    return (
      <EditForm
        constraints={c}
        onCancel={() => setEditing(false)}
        onSave={(next) => { onChange(next); setEditing(false); }}
      />
    );
  }

  return (
    <div className={`confirm-card${submitted ? " submitted" : ""}`}>
      <div className="card-title">{submitted ? "Your request" : "Here's what I understood"}</div>
      <dl className="constraint-rows">
        {rows.filter(([, values]) => values.length).map(([label, values]) => (
          <div className="constraint-row" key={label}>
            <dt>{label}</dt>
            <dd>{values.map((v) => <span className="chip" key={v}>{v}</span>)}</dd>
          </div>
        ))}
      </dl>
      {!submitted && (
        <div className="card-actions">
          <button className="btn secondary" onClick={() => setEditing(true)} disabled={disabled}>Edit</button>
          <button className="btn primary" onClick={() => onSubmit(c)} disabled={disabled}>Find schedules</button>
        </div>
      )}
    </div>
  );
}

function EditForm({ constraints, onSave, onCancel }: { constraints: Constraints; onSave: (c: Constraints) => void; onCancel: () => void }) {
  const [draft, setDraft] = useState({
    term: constraints.term,
    min: String(constraints.min_credits),
    max: String(constraints.max_credits),
    required: constraints.required.join(", "),
    optional: constraints.optional.join(", "),
    completed: constraints.completed.join(", "),
    avoid: constraints.prefs.avoid_days,
    earliest: constraints.prefs.earliest_start ?? "",
    latest: constraints.prefs.latest_end ?? "",
  });
  const min = Number(draft.min), max = Number(draft.max);
  const error = !Number.isInteger(min) || !Number.isInteger(max) || min < 0 || max < 0 ? "Credits must be whole numbers."
    : min > max ? "Minimum credits can't be more than the maximum."
    : !courses(draft.required).length && !courses(draft.optional).length ? "Add at least one required or optional course."
    : null;
  const set = (patch: Partial<typeof draft>) => setDraft({ ...draft, ...patch });
  const toggleDay = (day: Day) => set({ avoid: draft.avoid.includes(day) ? draft.avoid.filter((d) => d !== day) : [...draft.avoid, day] });

  const save = () => onSave({
    term: draft.term, min_credits: min, max_credits: max,
    required: courses(draft.required), optional: courses(draft.optional), completed: courses(draft.completed),
    prefs: { avoid_days: WEEKDAYS.filter((d) => draft.avoid.includes(d)), earliest_start: draft.earliest || null, latest_end: draft.latest || null },
  });

  return (
    <form className="confirm-card editing" onSubmit={(e) => { e.preventDefault(); if (!error) save(); }}>
      <div className="card-title">Edit your request</div>
      <label className="field">
        <span>Term</span>
        <select value={draft.term} onChange={(e) => set({ term: e.target.value })}>
          {[...new Set([draft.term, ...TERMS])].map((t) => <option key={t} value={t}>{formatTerm(t)}</option>)}
        </select>
      </label>
      <div className="field-row">
        <label className="field"><span>Min credits</span><input type="number" min={0} value={draft.min} onChange={(e) => set({ min: e.target.value })} /></label>
        <label className="field"><span>Max credits</span><input type="number" min={0} value={draft.max} onChange={(e) => set({ max: e.target.value })} /></label>
      </div>
      <label className="field"><span>Required courses</span><input value={draft.required} onChange={(e) => set({ required: e.target.value })} placeholder="CSCI 23500, MATH 15500" /></label>
      <label className="field"><span>Optional courses</span><input value={draft.optional} onChange={(e) => set({ optional: e.target.value })} /></label>
      <label className="field"><span>Completed courses</span><input value={draft.completed} onChange={(e) => set({ completed: e.target.value })} /></label>
      <fieldset className="field">
        <legend>Days to avoid</legend>
        <div className="day-toggles">
          {WEEKDAYS.map((d) => (
            <button type="button" key={d} className={`day-toggle${draft.avoid.includes(d) ? " on" : ""}`} aria-pressed={draft.avoid.includes(d)} onClick={() => toggleDay(d)}>{d}</button>
          ))}
        </div>
      </fieldset>
      <div className="field-row">
        <label className="field"><span>Start after</span><input type="time" value={draft.earliest} onChange={(e) => set({ earliest: e.target.value })} /></label>
        <label className="field"><span>End by</span><input type="time" value={draft.latest} onChange={(e) => set({ latest: e.target.value })} /></label>
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
      <div className="card-actions">
        <button type="button" className="btn secondary" onClick={onCancel}>Cancel</button>
        <button type="submit" className="btn primary" disabled={!!error}>Save</button>
      </div>
    </form>
  );
}

/** "csci 235, MATH15500" -> ["CSCI 235", "MATH 15500"] */
export function courses(text: string): string[] {
  return [...new Set(text.split(/[,;\n]/).map((s) => s.trim().toUpperCase().replace(/^([A-Z]+)\s*(\d)/, "$1 $2")).filter(Boolean))];
}

function longDay(day: Day) {
  return { Mon: "Mondays", Tue: "Tuesdays", Wed: "Wednesdays", Thu: "Thursdays", Fri: "Fridays", Sat: "Saturdays", Sun: "Sundays" }[day];
}

function timeWindow(c: Constraints): string[] {
  const { earliest_start: a, latest_end: b } = c.prefs;
  if (a && b) return [`${a}–${b}`];
  if (a) return [`After ${a}`];
  if (b) return [`Before ${b}`];
  return [];
}
