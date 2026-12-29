import { useReducer } from "react";
import { interpret, isDemoMode, plan } from "./api/client";
import { ApiError, type Constraints, type Day } from "./api/types";
import { ChatPanel } from "./components/ChatPanel";
import { Header } from "./components/Header";
import { SchedulePanel } from "./components/SchedulePanel";
import { chatReducer, initialState, type ChatState, type Message } from "./state/chat";

export default function App() {
  const [state, dispatch] = useReducer(chatReducer, initialState);

  async function runInterpret(text: string) {
    try {
      dispatch({ type: "interpreted", constraints: await interpret(text) });
    } catch (error) {
      if (error instanceof ApiError && error.kind === "needs_info") dispatch({ type: "needsInfo", text: error.message });
      else dispatch({ type: "failed", text: errorText(error), retry: { type: "interpret", text } });
    }
  }

  async function runPlan(constraints: Constraints) {
    try {
      dispatch({ type: "planned", result: await plan(constraints) });
    } catch (error) {
      if (error instanceof ApiError && error.kind === "needs_info") {
        // e.g. a course outside the supported catalog: explain, then reopen the card to fix it.
        dispatch({ type: "needsInfo", text: error.message });
        dispatch({ type: "editRequest" });
      } else {
        dispatch({ type: "failed", text: errorText(error), retry: { type: "plan", constraints } });
      }
    }
  }

  const send = (text: string) => {
    dispatch({ type: "send", text });
    void runInterpret(text);
  };

  const findSchedules = (id: number, constraints: Constraints) => {
    dispatch({ type: "planStarted", id, constraints });
    void runPlan(constraints);
  };

  const retry = (message: Extract<Message, { kind: "error" }>) => {
    dispatch({ type: "retry", id: message.id });
    if (message.retry.type === "interpret") void runInterpret(message.retry.text);
    else void runPlan(message.retry.constraints);
  };

  /** "I've taken these": add the missing prerequisites as completed and plan again. */
  const addCompleted = (resultsId: number, courses: string[]) => {
    const base = state.result?.constraints ?? currentConstraints(state);
    if (!base) return;
    const next = { ...base, completed: [...new Set([...base.completed, ...courses])] };
    dispatch({ type: "addCompleted", resultsId, courses, constraints: next });
    void runPlan(next);
  };

  const constraints = currentConstraints(state);
  return (
    <div className="app">
      <Header term={constraints?.term ?? null} demo={isDemoMode} />
      <main className="app-main">
        <ChatPanel
          state={state}
          onSend={send}
          onEditConstraints={(id, c) => dispatch({ type: "editConstraints", id, constraints: c })}
          onFindSchedules={findSchedules}
          onRetry={retry}
          onEditRequest={() => dispatch({ type: "editRequest" })}
          onAddCompleted={addCompleted}
        />
        <SchedulePanel
          state={state}
          term={constraints?.term ?? DEFAULT_TERM}
          avoidDays={(constraints?.prefs.avoid_days ?? []) as Day[]}
          onSelectPlanner={(planner) => dispatch({ type: "selectPlanner", planner })}
          onSelectResult={(index) => dispatch({ type: "selectResult", index })}
          onEditRequest={() => dispatch({ type: "editRequest" })}
          onAddCompleted={(courses) => {
            const latest = [...state.messages].reverse().find((m) => m.kind === "results");
            if (latest) addCompleted(latest.id, courses);
          }}
        />
      </main>
    </div>
  );
}

const DEFAULT_TERM = "2026-fall";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong.";
}

/** The constraints behind what's on screen: the result's, or the latest confirm card's. */
function currentConstraints(state: ChatState): Constraints | null {
  if (state.result) return state.result.constraints;
  for (let i = state.messages.length - 1; i >= 0; i--) {
    const m = state.messages[i];
    if (m.kind === "confirm") return m.constraints;
  }
  return null;
}
