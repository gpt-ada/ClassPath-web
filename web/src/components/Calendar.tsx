import type { Day, MeetingDetail } from "../api/types";
import { buildBlocks, formatRange, formatTime, hourRange, visibleDays } from "../lib/calendar";
import { dateOfDay, formatShort, meetsOn, toIso } from "../lib/dates";

const DAY_NAMES: Record<Day, string> = { Mon: "Monday", Tue: "Tuesday", Wed: "Wednesday", Thu: "Thursday", Fri: "Friday", Sat: "Saturday", Sun: "Sunday" };
const HOUR_HEIGHT = 48; // px per hour

interface Props {
  details: MeetingDetail[];
  avoidDays: Day[];
  /** Monday of the week shown; null hides dates and shows the weekly pattern. */
  weekStart: Date | null;
  /** First and last class dates of the term. */
  range: { start: Date; end: Date } | null;
}

export function Calendar({ details, avoidDays, weekStart, range }: Props) {
  const { blocks, unscheduled } = buildBlocks(details);
  const { first, last } = hourRange(blocks);
  const days = visibleDays(blocks);
  const hours = Array.from({ length: last - first }, (_, i) => first + i);
  const top = (minutes: number) => ((minutes - first * 60) / 60) * HOUR_HEIGHT;
  const today = toIso(new Date());

  const columns = days.map((day) => {
    const date = weekStart ? dateOfDay(weekStart, day) : null;
    const outside = !!(date && range && (date < range.start || date > range.end));
    return { day, date, outside, avoided: avoidDays.includes(day), isToday: !!date && toIso(date) === today };
  });

  return (
    <div className="calendar" role="region" aria-label="Weekly schedule">
      <div className="cal-head" style={{ gridTemplateColumns: `64px repeat(${days.length}, 1fr)` }}>
        <div />
        {columns.map((c) => (
          <div key={c.day} className={`cal-day${c.avoided ? " avoided" : ""}${c.outside ? " outside" : ""}`}>
            <abbr title={DAY_NAMES[c.day]}>{c.day}</abbr>
            {c.date && <span className={`cal-date${c.isToday ? " today" : ""}`}>{formatShort(c.date)}</span>}
          </div>
        ))}
      </div>
      <div className="cal-scroll">
        <div className="cal-body" style={{ gridTemplateColumns: `64px repeat(${days.length}, 1fr)`, height: hours.length * HOUR_HEIGHT }}>
          <div className="cal-hours">
            {hours.map((h) => <div key={h} className="cal-hour" style={{ top: top(h * 60) }}>{formatTime(h * 60)}</div>)}
          </div>
          {columns.map((c) => (
            <div
              key={c.day}
              className={`cal-col${c.avoided ? " avoided" : ""}${c.outside ? " outside" : ""}`}
              aria-label={c.date ? `${DAY_NAMES[c.day]}, ${formatShort(c.date)}${c.outside ? " (no classes this day)" : ""}` : DAY_NAMES[c.day]}
            >
              {hours.map((h) => <div key={h} className="cal-line" style={{ top: top(h * 60) }} />)}
              {blocks
                .filter((b) => b.day === c.day && !c.outside && (!c.date || meetsOn(c.date, b.startDate, b.endDate)))
                .map((b) => (
                  <div
                    key={b.key} className={`course-block${c.avoided ? " on-avoided-day" : ""}`}
                    style={{ top: top(b.start) + 2, height: Math.max(top(b.end) - top(b.start) - 4, 22), background: b.color.bg, borderLeftColor: b.color.accent }}
                    title={`${b.courseId} · ${b.component} · ${DAY_NAMES[c.day]} ${formatRange(b.start, b.end)}${c.avoided ? " · on a day you asked to avoid" : ""}`}
                  >
                    <div className="course-code">
                      {b.courseId}
                      {c.avoided && <span className="avoid-flag" aria-label="on a day you asked to avoid">!</span>}
                    </div>
                    <div className="course-meta">{b.component} · {formatRange(b.start, b.end)}</div>
                  </div>
                ))}
            </div>
          ))}
        </div>
      </div>
      {unscheduled.length > 0 && (
        <div className="cal-unscheduled">
          <strong>No set meeting time:</strong>{" "}
          {unscheduled.map((u) => `${u.course_id} (${u.schedule_type === "asynchronous" ? "online" : "time not listed"})`).join(", ")}
        </div>
      )}
    </div>
  );
}
