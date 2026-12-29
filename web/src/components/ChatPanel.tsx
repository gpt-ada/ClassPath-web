import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import type { Constraints } from "../api/types";
import type { ChatState, Message } from "../state/chat";
import { isBusy } from "../state/chat";
import { ConfirmCard } from "./ConfirmCard";

export const EXAMPLE_PROMPTS = [
  "Fall 2026, 12 to 15 credits. I completed CSCI 13500, CSCI 15000, CSCI 16000 and MATH 15000. I need CSCI 23500. I would also take CSCI 26000, MATH 15500 or STAT 21300. No Fridays.",
  "Fall 2026, 3 to 6 credits. I completed CSCI 13500, CSCI 15000 and MATH 15000. I need CSCI 23500, no Fridays.",
  "Fall 2026, 12 to 15 credits. I need CSCI 23500.",
];
const PROMPT_LABELS = [
  "Full-time Fall 2026 with CSCI 23500, no Fridays",
  "Just CSCI 23500 next fall (3–6 credits)",
  "12–15 credits but only one course (can't be scheduled)",
];

const PLANNING_STEPS = [
  "Understood your request",
  "Loading course sections",
  "Building schedules with CSP and RL",
  "Checking conflicts and prerequisites",
];

interface Props {
  state: ChatState;
  onSend: (text: string) => void;
  onEditConstraints: (id: number, c: Constraints) => void;
  onFindSchedules: (id: number, c: Constraints) => void;
  onRetry: (message: Extract<Message, { kind: "error" }>) => void;
  onEditRequest: () => void;
  onAddCompleted: (resultsId: number, courses: string[]) => void;
}

export function ChatPanel({ state, onSend, onEditConstraints, onFindSchedules, onRetry, onEditRequest, onAddCompleted }: Props) {
  const busy = isBusy(state.phase);
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => { endRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" }); }, [state.messages.length, state.phase]);

  return (
    <section className="chat-panel" aria-label="ClassPath assistant">
      <div className="conversation" aria-live="polite">
        {state.messages.length === 0 ? (
          <Welcome onPick={onSend} />
        ) : (
          <div className="thread">
            {state.messages.map((m) => (
              <MessageView
                key={m.id} message={m} busy={busy}
                onEditConstraints={onEditConstraints} onFindSchedules={onFindSchedules} onRetry={onRetry} onEditRequest={onEditRequest}
                onAddCompleted={onAddCompleted}
              />
            ))}
            {state.phase === "interpreting" && <Typing />}
            {state.phase === "planning" && <Progress />}
            <div ref={endRef} />
          </div>
        )}
      </div>
      <Composer disabled={busy} onSend={onSend} />
    </section>
  );
}

function Welcome({ onPick }: { onPick: (text: string) => void }) {
  return (
    <div className="welcome">
      <h1>Welcome to ClassPath</h1>
      <p>Tell me your semester, credit range, the courses you need, and any days or times to avoid. I'll build schedules and compare two planners.</p>
      <div className="examples">
        <div className="eyebrow">Try asking</div>
        {EXAMPLE_PROMPTS.map((prompt, i) => (
          <button key={prompt} className="prompt-chip" onClick={() => onPick(prompt)} title={prompt}>{PROMPT_LABELS[i]}</button>
        ))}
      </div>
    </div>
  );
}

function MessageView({ message: m, busy, onEditConstraints, onFindSchedules, onRetry, onEditRequest, onAddCompleted }: { message: Message; busy: boolean } & Omit<Props, "state" | "onSend">) {
  switch (m.kind) {
    case "user":
      return <div className="msg user"><div className="bubble">{m.text}</div></div>;
    case "bot":
      return <BotRow><div className="bubble">{m.text}</div></BotRow>;
    case "confirm":
      return (
        <div className="msg indent">
          <ConfirmCard
            constraints={m.constraints} submitted={m.submitted} disabled={busy}
            onChange={(c) => onEditConstraints(m.id, c)} onSubmit={(c) => onFindSchedules(m.id, c)}
          />
        </div>
      );
    case "results": {
      const s = m.summary;
      const cantSchedule = s.status === "infeasible" || s.status === "none";
      const missing = [...new Set((s.prereqs ?? []).flatMap((p) => p.missing))];
      const hasChoices = !m.prereqsAdded && (s.prereqs ?? []).some((p) => p.choices.length > 0);
      return (
        <>
          <BotRow><div className="bubble">{s.headline}</div></BotRow>
          <div className="msg indent">
            <div className="panel">
              {s.status === "infeasible" ? (
                <p className="panel-text">{s.csp}</p>
              ) : (
                <>
                  <PlannerLine name="CSP" ok={s.status === "both" || s.status === "csp_only"} text={s.csp} />
                  <PlannerLine name="RL" ok={s.status === "both" || s.status === "rl_only"} text={s.rl} />
                </>
              )}
              {s.status !== "none" && s.status !== "infeasible" && s.prereqs?.map((p) => <p key={p.course} className="panel-note">{p.message}</p>)}
              {missing.length > 0 && !m.prereqsAdded && (
                <div className="prereq-fix">
                  <div className="prereq-fix-label">Add as completed</div>
                  <div className="prereq-chips">{missing.map((c) => <span className="chip" key={c}>{c}</span>)}</div>
                  <div className="prereq-actions">
                    <button className="btn primary small" onClick={() => onAddCompleted(m.id, missing)} disabled={busy}>I've taken these</button>
                    <button className="btn secondary small" onClick={onEditRequest} disabled={busy}>Edit request</button>
                  </div>
                </div>
              )}
              {hasChoices && <p className="panel-note">For “one of” requirements, add the course you took with Edit request.</p>}
              {cantSchedule && missing.length === 0 && <button className="btn secondary small" onClick={onEditRequest} disabled={busy}>Edit request</button>}
            </div>
          </div>
        </>
      );
    }
    case "error":
      return (
        <BotRow>
          <div className="bubble error" role="alert">
            <strong>ClassPath is unavailable right now</strong>
            <span>{m.text} Your message is saved, so you can try again without retyping it.</span>
            <button className="btn danger small" onClick={() => onRetry(m)} disabled={busy}>
              <RetryIcon /> Try again
            </button>
          </div>
        </BotRow>
      );
  }
}

function BotRow({ children }: { children: ReactNode }) {
  return <div className="msg bot"><div className="avatar" aria-hidden="true">CP</div>{children}</div>;
}

function PlannerLine({ name, ok, text }: { name: string; ok: boolean; text: string }) {
  return (
    <div className="planner-line">
      <span className={`dot ${ok ? "ok" : "warn"}`} aria-hidden="true" />
      <div><div className="planner-name">{name}{!ok && <span className="sr-only"> (no schedule)</span>}</div><div className="planner-text">{text}</div></div>
    </div>
  );
}

function Typing() {
  return (
    <BotRow>
      <div className="bubble typing" aria-label="ClassPath is reading your request"><span /><span /><span /></div>
      <span className="typing-label">Reading your request…</span>
    </BotRow>
  );
}

function Progress() {
  const [active, setActive] = useState(1);
  useEffect(() => {
    const timer = setInterval(() => setActive((a) => Math.min(a + 1, PLANNING_STEPS.length - 1)), 1500);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="msg indent">
      <ol className="panel steps" aria-label="Planning progress">
        {PLANNING_STEPS.map((label, i) => {
          const state = i < active ? "done" : i === active ? "active" : "waiting";
          return (
            <li key={label} className={`step ${state}`}>
              <span className="step-dot" aria-hidden="true">{state === "done" && <CheckIcon />}</span>
              {label}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function Composer({ disabled, onSend }: { disabled: boolean; onSend: (text: string) => void }) {
  const [text, setText] = useState("");
  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    const value = text.trim();
    if (!value || disabled) return;
    onSend(value);
    setText("");
  };
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) submit(e);
  };
  return (
    <form className="composer" onSubmit={submit}>
      <div className="chat-input">
        <label htmlFor="chat-box" className="sr-only">Message ClassPath</label>
        <textarea
          id="chat-box" rows={1} value={text} maxLength={2000}
          placeholder="Describe the schedule you want…"
          onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown}
        />
        <button type="submit" className="send" disabled={disabled || !text.trim()} aria-label="Send message">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </button>
      </div>
      <p className="disclaimer">ClassPath can make mistakes. Confirm sections in CUNYfirst before registering.</p>
    </form>
  );
}

function CheckIcon() {
  return <svg width="10" height="10" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

function RetryIcon() {
  return <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}
