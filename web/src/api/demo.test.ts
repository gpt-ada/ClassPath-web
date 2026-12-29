import { describe, expect, it } from "vitest";
import { buildDemoResult, parseDemoMessage } from "./demo";
import { ApiError } from "./types";

const FULL = "Fall 2026, 12 to 15 credits. I completed CSCI 13500, CSCI 15000 and MATH 15000. I need CSCI 23500. I would also take CSCI 26000, MATH 15500 or STAT 21300. No Fridays.";

describe("demo mode", () => {
  it("parses a typical request", () => {
    const c = parseDemoMessage(FULL);
    expect(c).toMatchObject({ term: "2026-fall", min_credits: 12, max_credits: 15, required: ["CSCI 23500"],
      optional: ["CSCI 26000", "MATH 15500", "STAT 21300"], completed: ["CSCI 13500", "CSCI 15000", "MATH 15000"] });
    expect(c.prefs.avoid_days).toEqual(["Fri"]);
  });

  it("asks for a credit range when it's missing", () => {
    expect(() => parseDemoMessage("Fall 2026, I need CSCI 23500")).toThrow(ApiError);
  });

  it("matches the real planners' behavior on the sample requests", () => {
    expect(buildDemoResult(parseDemoMessage(FULL)).summary?.status).toBe("csp_only");
    expect(buildDemoResult(parseDemoMessage("Fall 2026, 3 to 6 credits. I completed CSCI 13500, CSCI 15000 and MATH 15000. I need CSCI 23500.")).summary?.status).toBe("both");
    expect(buildDemoResult(parseDemoMessage("Fall 2026, 12 to 15 credits. I need CSCI 23500.")).summary?.status).toBe("infeasible");
  });
});

describe("demo days to avoid", () => {
  it("moves a course to another section when its usual days are avoided", () => {
    const c = parseDemoMessage("Fall 2026, 3 to 6 credits. I completed CSCI 13500, CSCI 15000 and MATH 15000. I need CSCI 23500. No Tuesdays or Thursdays.");
    expect(c.prefs.avoid_days).toEqual(["Tue", "Thu"]);
    const days = buildDemoResult(c).csp.schedules[0].meeting_details![0].meetings[0].days;
    expect(days).toEqual(["Mon", "Wed"]);
  });

  it("keeps the only section when nothing else fits, so the UI can warn", () => {
    const c = parseDemoMessage("Fall 2026, 3 to 6 credits. I need STAT 21300. No Tuesdays.");
    expect(buildDemoResult(c).csp.schedules[0].meeting_details![0].meetings[0].days).toEqual(["Tue", "Thu"]);
  });
});

describe("demo prerequisites", () => {
  it("explains missing prerequisites like the backend", () => {
    const r = buildDemoResult(parseDemoMessage("Fall 2026, 3 to 6 credits. I completed CSCI 15000. I need CSCI 23500."));
    expect(r.summary?.status).toBe("none");
    expect(r.summary?.headline).toBe("You're missing prerequisites for CSCI 23500.");
    expect(r.summary?.prereqs?.[0].missing).toEqual(["CSCI 13500", "MATH 15000"]);
    expect(r.summary?.csp).toBe("CSCI 23500 requires CSCI 13500 and MATH 15000 (C or better). If you've taken them, add them as completed.");
  });

  it("drops an optional course with missing prerequisites but schedules the rest", () => {
    const r = buildDemoResult(parseDemoMessage("Fall 2026, 3 to 9 credits. I need STAT 21300. I would also take CSCI 23500."));
    expect(r.csp.schedules[0].meeting_details!.map((d) => d.course_id)).toEqual(["STAT 21300"]);
    expect(r.summary?.csp).toContain("It left out CSCI 23500 because of missing prerequisites.");
  });
});

describe("demo parsing of everyday phrasing", () => {
  const PROMPT = "For Fall 2026, I've completed CSCI 135, CSCI 150, CSCI 160, MATH 150 and CSCI 235. I need CSCI 260 and I want courses related to artificial intelligence. Between 6 and 12 credits, no Fridays.";

  it("understands 'between X and Y', short codes and an AI interest", () => {
    const c = parseDemoMessage(PROMPT);
    expect(c).toMatchObject({ min_credits: 6, max_credits: 12, required: ["CSCI 26000"], optional: ["CSCI 35000"],
      completed: ["CSCI 13500", "CSCI 15000", "CSCI 16000", "MATH 15000", "CSCI 23500"] });
    expect(c.prefs.avoid_days).toEqual(["Fri"]);
  });

  it("explains the AI course's prerequisites, then schedules both once they're added", () => {
    const c = parseDemoMessage(PROMPT);
    const first = buildDemoResult(c);
    expect(first.summary?.headline).toBe("You're missing prerequisites for CSCI 35000.");
    expect(first.summary?.prereqs?.[0].missing).toEqual(["CSCI 33500", "STAT 21300"]);
    const second = buildDemoResult({ ...c, completed: [...c.completed, "CSCI 33500", "STAT 21300"] });
    expect(second.summary?.status).toBe("both");
    expect(second.csp.schedules[0].credits).toBe(6);
  });

  it("accepts exactly N credits", () => {
    expect(parseDemoMessage("Fall 2026, exactly 3 credits. I need CSCI 26000.")).toMatchObject({ min_credits: 3, max_credits: 3 });
  });
});
