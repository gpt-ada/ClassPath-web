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
    expect(buildDemoResult(parseDemoMessage("Fall 2026, 3 to 6 credits. I need CSCI 23500.")).summary?.status).toBe("both");
    expect(buildDemoResult(parseDemoMessage("Fall 2026, 12 to 15 credits. I need CSCI 23500.")).summary?.status).toBe("infeasible");
  });
});

describe("demo days to avoid", () => {
  it("moves a course to another section when its usual days are avoided", () => {
    const c = parseDemoMessage("Fall 2026, 3 to 6 credits. I need CSCI 23500. No Tuesdays or Thursdays.");
    expect(c.prefs.avoid_days).toEqual(["Tue", "Thu"]);
    const days = buildDemoResult(c).csp.schedules[0].meeting_details![0].meetings[0].days;
    expect(days).toEqual(["Mon", "Wed"]);
  });

  it("keeps the only section when nothing else fits, so the UI can warn", () => {
    const c = parseDemoMessage("Fall 2026, 3 to 6 credits. I need STAT 21300. No Tuesdays.");
    expect(buildDemoResult(c).csp.schedules[0].meeting_details![0].meetings[0].days).toEqual(["Tue", "Thu"]);
  });
});
