import { describe, expect, it } from "vitest";
import type { MeetingDetail, PlanResult } from "../api/types";
import { buildBlocks, formatRange, formatTerm, hourRange, summarize, visibleDays } from "./calendar";

const detail = (course: string, days: string[], start: string, end: string, type = "scheduled"): MeetingDetail => ({
  course_id: course, section_id: course + "-01", component: "lecture", schedule_type: type,
  meetings: [{ days: days as MeetingDetail["meetings"][0]["days"], start, end }],
});

describe("buildBlocks", () => {
  it("makes one block per meeting day with a stable color per course", () => {
    const { blocks, unscheduled } = buildBlocks([detail("CSCI 23500", ["Tue", "Thu"], "08:30", "09:45"), detail("MATH 15500", ["Tue"], "11:00", "12:50")]);
    expect(blocks).toHaveLength(3);
    expect(blocks[0]).toMatchObject({ courseId: "CSCI 23500", day: "Tue", start: 510, end: 585, component: "Lecture" });
    expect(blocks[0].color).toBe(blocks[1].color);
    expect(blocks[2].color).not.toBe(blocks[0].color);
    expect(unscheduled).toHaveLength(0);
  });

  it("lists online or untimed sections separately", () => {
    const online = { ...detail("CSCI 10000", [], "", ""), schedule_type: "asynchronous", meetings: [{ days: null, start: null, end: null }] };
    const { blocks, unscheduled } = buildBlocks([online]);
    expect(blocks).toHaveLength(0);
    expect(unscheduled.map((u) => u.course_id)).toEqual(["CSCI 10000"]);
  });
});

describe("grid range", () => {
  it("defaults to 8 AM–10 PM and widens for early or late classes", () => {
    expect(hourRange([])).toEqual({ first: 8, last: 22 });
    const { blocks } = buildBlocks([detail("X 1", ["Mon"], "07:00", "08:15"), detail("Y 2", ["Mon"], "21:30", "22:45")]);
    expect(hourRange(blocks)).toEqual({ first: 7, last: 23 });
  });

  it("adds weekend columns only when needed", () => {
    expect(visibleDays([])).toEqual(["Mon", "Tue", "Wed", "Thu", "Fri"]);
    const { blocks } = buildBlocks([detail("X 1", ["Sat"], "10:00", "12:00")]);
    expect(visibleDays(blocks)).toContain("Sat");
  });
});

describe("formatting", () => {
  it("formats time ranges and terms", () => {
    expect(formatRange(510, 585)).toBe("8:30–9:45 AM");
    expect(formatRange(660, 770)).toBe("11 AM–12:50 PM");
    expect(formatRange(1140, 1215)).toBe("7–8:15 PM");
    expect(formatTerm("2026-fall")).toBe("Fall 2026");
  });
});

describe("summarize", () => {
  const base = { constraints: {} as PlanResult["constraints"], csp: { schedules: [{}] }, rl: { schedules: [] } } as PlanResult;
  it("derives a summary when the backend doesn't send one", () => {
    expect(summarize(base).status).toBe("csp_only");
  });
  it("prefers the backend summary", () => {
    const summary = { status: "infeasible" as const, headline: "h", csp: "c", rl: "r" };
    expect(summarize({ ...base, summary })).toBe(summary);
  });
});

describe("avoided days", () => {
  it("finds classes that land on avoided days", async () => {
    const { avoidedDayClasses, listDays } = await import("./calendar");
    const result = avoidedDayClasses([detail("STAT 21300", ["Tue", "Thu"], "17:30", "18:45"), detail("CSCI 23500", ["Mon", "Wed"], "10:00", "11:15")], ["Thu", "Tue", "Fri"]);
    expect(result).toEqual({ courses: ["STAT 21300"], days: ["Tue", "Thu"] });
    expect(listDays(result.days)).toBe("Tuesdays and Thursdays");
    expect(listDays(["Mon", "Tue", "Fri"])).toBe("Mondays, Tuesdays and Fridays");
  });
});
