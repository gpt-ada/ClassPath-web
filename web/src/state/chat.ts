import type { Constraints, PlanResult, Planner, Summary } from "../api/types";
import { firstPlannerWithResults, summarize } from "../lib/calendar";

export type Phase = "idle" | "interpreting" | "confirming" | "planning" | "done" | "error";

export type Retry = { type: "interpret"; text: string } | { type: "plan"; constraints: Constraints };

export type Message =
  | { id: number; kind: "user"; text: string }
  | { id: number; kind: "bot"; text: string }
  | { id: number; kind: "confirm"; constraints: Constraints; submitted: boolean }
  | { id: number; kind: "results"; summary: Summary; prereqsAdded?: boolean }
  | { id: number; kind: "error"; text: string; retry: Retry };

export interface ChatState {
  phase: Phase;
  messages: Message[];
  result: PlanResult | null;
  planner: Planner;
  resultIndex: number;
  nextId: number;
}

export type Action =
  | { type: "send"; text: string }
  | { type: "interpreted"; constraints: Constraints }
  | { type: "needsInfo"; text: string }
  | { type: "failed"; text: string; retry: Retry }
  | { type: "retry"; id: number }
  | { type: "editConstraints"; id: number; constraints: Constraints }
  | { type: "planStarted"; id: number; constraints: Constraints }
  | { type: "planned"; result: PlanResult }
  | { type: "editRequest" }
  | { type: "addCompleted"; resultsId: number; courses: string[]; constraints: Constraints }
  | { type: "selectPlanner"; planner: Planner }
  | { type: "selectResult"; index: number };

export const initialState: ChatState = {
  phase: "idle", messages: [], result: null, planner: "csp", resultIndex: 0, nextId: 1,
};

type NewMessage = Message extends infer M ? (M extends Message ? Omit<M, "id"> : never) : never;

function push(state: ChatState, ...messages: NewMessage[]): ChatState {
  let id = state.nextId;
  return { ...state, messages: [...state.messages, ...messages.map((m) => ({ ...m, id: id++ }) as Message)], nextId: id };
}

export function chatReducer(state: ChatState, action: Action): ChatState {
  switch (action.type) {
    case "send":
      return { ...push(state, { kind: "user", text: action.text }), phase: "interpreting", result: null, resultIndex: 0 };
    case "interpreted":
      return {
        ...push(state,
          { kind: "bot", text: "Here's what I understood. Check it over and edit anything that looks off." },
          { kind: "confirm", constraints: action.constraints, submitted: false }),
        phase: "confirming",
      };
    case "needsInfo":
      return { ...push(state, { kind: "bot", text: action.text }), phase: "idle" };
    case "failed":
      return { ...push(state, { kind: "error", text: action.text, retry: action.retry }), phase: "error" };
    case "retry": {
      const target = state.messages.find((m) => m.id === action.id);
      if (target?.kind !== "error") return state;
      return {
        ...state,
        messages: state.messages.filter((m) => m.id !== action.id),
        phase: target.retry.type === "interpret" ? "interpreting" : "planning",
      };
    }
    case "editConstraints":
      return {
        ...state,
        messages: state.messages.map((m) => (m.id === action.id && m.kind === "confirm" ? { ...m, constraints: action.constraints } : m)),
      };
    case "planStarted":
      return {
        ...push(
          { ...state, messages: state.messages.map((m) => (m.id === action.id && m.kind === "confirm" ? { ...m, constraints: action.constraints, submitted: true } : m)) },
          { kind: "bot", text: "Got it. Building your schedules now." },
        ),
        phase: "planning",
      };
    case "planned":
      return {
        ...push(state, { kind: "results", summary: summarize(action.result) }),
        phase: "done", result: action.result, planner: firstPlannerWithResults(action.result), resultIndex: 0,
      };
    case "editRequest": {
      const constraints = state.result?.constraints ?? lastConstraints(state);
      if (!constraints) return state;
      return { ...push(state, { kind: "confirm", constraints, submitted: false }), phase: "confirming" };
    }
    case "addCompleted": {
      const marked = { ...state, messages: state.messages.map((m) => (m.id === action.resultsId && m.kind === "results" ? { ...m, prereqsAdded: true } : m)) };
      const list = action.courses.length === 1 ? action.courses[0] : `${action.courses.slice(0, -1).join(", ")} and ${action.courses.at(-1)}`;
      return {
        ...push(marked,
          { kind: "bot", text: `Added ${list} as completed. Building your schedules again.` },
          { kind: "confirm", constraints: action.constraints, submitted: true }),
        phase: "planning", result: null, resultIndex: 0,
      };
    }
    case "selectPlanner":
      return { ...state, planner: action.planner, resultIndex: 0 };
    case "selectResult":
      return { ...state, resultIndex: action.index };
  }
}

function lastConstraints(state: ChatState): Constraints | null {
  for (let i = state.messages.length - 1; i >= 0; i--) {
    const m = state.messages[i];
    if (m.kind === "confirm") return m.constraints;
  }
  return null;
}

/** The chat box is locked while a request is in flight. */
export const isBusy = (phase: Phase) => phase === "interpreting" || phase === "planning";
