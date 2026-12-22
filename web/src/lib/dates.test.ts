import { describe, expect, it } from "vitest";
import type { MeetingDetail } from "../api/types";
import { dateOfDay, formatShort, formatWeek, meetsOn, mondayOf, parseDate, termRange, toIso } from "./dates";

describe("dates", () => {
  it("finds the Monday of a week without timezone drift", () => {
    expect(toIso(mondayOf(parseDate("2026-08-28")))).toBe("2026-08-24"); // Fri -> Mon
    expect(toIso(mondayOf(parseDate("2026-08-24")))).toBe("2026-08-24");
    expect(toIso(mondayOf(parseDate("2026-08-30")))).toBe("2026-08-24"); // Sun belongs to the week before
  });

  it("formats day and week labels", () => {
    const monday = parseDate("2026-08-24");
    expect(formatShort(dateOfDay(monday, "Thu"))).toBe("Aug 27");
    expect(formatWeek(monday)).toBe("Aug 24 – 28, 2026");
    expect(formatWeek(parseDate("2026-08-31"))).toBe("Aug 31 – Sept 4, 2026");
    expect(formatWeek(parseDate("2026-12-28"))).toBe("Dec 28, 2026 – Jan 1, 2027");
  });

  it("uses section dates when the schedule has them, else the term table", () => {
    const detail = { course_id: "X", section_id: "S", component: null, schedule_type: "scheduled",
      meetings: [{ days: ["Mon"], start: "09:00", end: "10:00", start_date: "2026-09-01", end_date: "2026-12-10" }] } as MeetingDetail;
    expect(toIso(termRange("2026-fall", [detail])!.start)).toBe("2026-09-01");
    expect(toIso(termRange("2026-fall", [])!.end)).toBe("2026-12-21");
    expect(termRange("2030-fall", [])).toBeNull();
  });

  it("checks whether a class meets on a date", () => {
    expect(meetsOn(parseDate("2026-08-27"), "2026-08-28", "2026-12-21")).toBe(false);
    expect(meetsOn(parseDate("2026-09-01"), "2026-08-28", "2026-12-21")).toBe(true);
    expect(meetsOn(parseDate("2026-09-01"), null, null)).toBe(true);
  });
});

describe("week of first classes", () => {
  it("skips a first week with no meetings", async () => {
    const { firstClassWeek, meetingsInWeek } = await import("./dates");
    const range = { start: parseDate("2026-08-28"), end: parseDate("2026-12-21") };
    const blocks = [{ day: "Tue" as const, startDate: "2026-08-28", endDate: "2026-12-21" }, { day: "Thu" as const, startDate: "2026-08-28", endDate: "2026-12-21" }];
    expect(toIso(firstClassWeek(blocks, range)!)).toBe("2026-08-31");
    expect(meetingsInWeek(blocks, parseDate("2026-08-24"), range)).toBe(0);
    expect(meetingsInWeek(blocks, parseDate("2026-08-31"), range)).toBe(2);
  });
});
