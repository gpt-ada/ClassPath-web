import { describe, expect, it } from "vitest";
import type { Constraints, PlanResult } from "../api/types";
import { chatReducer, initialState, isBusy } from "./chat";

const constraints: Constraints = {
  term: "2026-fall", required: ["CSCI 23500"], optional: [], completed: [], min_credits: 3, max_credits: 6,
  prefs: { earliest_start: null, latest_end: null, avoid_days: ["Fri"] },
};

describe("chat flow", () => {
  it("goes from sending to confirming to results", () => {
    let s = chatReducer(initialState, { type: "send", text: "Fall 2026, 3 to 6 credits, CSCI 23500" });
    expect(s.phase).toBe("interpreting");
    expect(isBusy(s.phase)).toBe(true);

    s = chatReducer(s, { type: "interpreted", constraints });
    expect(s.phase).toBe("confirming");
    const card = s.messages.find((m) => m.kind === "confirm")!;

    const edited = { ...constraints, max_credits: 9 };
    s = chatReducer(s, { type: "planStarted", id: card.id, constraints: edited });
    expect(s.phase).toBe("planning");
    const submitted = s.messages.find((m) => m.id === card.id);
    expect(submitted).toMatchObject({ submitted: true, constraints: { max_credits: 9 } });

    const result: PlanResult = { constraints: edited, csp: { schedules: [] }, rl: { schedules: [{}] } };
    s = chatReducer(s, { type: "planned", result });
    expect(s.phase).toBe("done");
    expect(s.planner).toBe("rl"); // opens on the planner that found something
    expect(s.messages.at(-1)).toMatchObject({ kind: "results", summary: { status: "rl_only" } });
  });

  it("asks a follow-up when information is missing", () => {
    let s = chatReducer(initialState, { type: "send", text: "Fall 2026" });
    s = chatReducer(s, { type: "needsInfo", text: "What credit range do you want?" });
    expect(s.phase).toBe("idle");
    expect(s.messages.at(-1)).toMatchObject({ kind: "bot", text: "What credit range do you want?" });
  });

  it("keeps the request for retry after a failure", () => {
    let s = chatReducer(initialState, { type: "send", text: "hello" });
    s = chatReducer(s, { type: "failed", text: "Offline.", retry: { type: "interpret", text: "hello" } });
    expect(s.phase).toBe("error");
    const error = s.messages.at(-1)!;
    s = chatReducer(s, { type: "retry", id: error.id });
    expect(s.phase).toBe("interpreting");
    expect(s.messages.some((m) => m.kind === "error")).toBe(false);
  });

  it("adds missing prerequisites as completed and plans again", () => {
    let s = chatReducer(initialState, { type: "planned", result: { constraints, csp: { schedules: [] }, rl: { schedules: [] } } });
    const results = s.messages.at(-1)!;
    const next = { ...constraints, completed: ["CSCI 13500"] };
    s = chatReducer(s, { type: "addCompleted", resultsId: results.id, courses: ["CSCI 13500"], constraints: next });
    expect(s.phase).toBe("planning");
    expect(s.messages.find((m) => m.id === results.id)).toMatchObject({ prereqsAdded: true });
    expect(s.messages.at(-2)).toMatchObject({ kind: "bot", text: "Added CSCI 13500 as completed. Building your schedules again." });
    expect(s.messages.at(-1)).toMatchObject({ kind: "confirm", submitted: true, constraints: { completed: ["CSCI 13500"] } });
  });

  it("reopens an editable card from the last result", () => {
    let s = chatReducer(initialState, { type: "planned", result: { constraints, csp: { schedules: [] }, rl: { schedules: [] } } });
    s = chatReducer(s, { type: "editRequest" });
    expect(s.phase).toBe("confirming");
    expect(s.messages.at(-1)).toMatchObject({ kind: "confirm", submitted: false });
  });
});
