import type { Day, MeetingDetail } from "../api/types";
import { buildBlocks, formatRange, formatTime, hourRange, visibleDays } from "../lib/calendar";

const DAY_NAMES: Record<Day, string> = { Mon: "Monday", Tue: "Tuesday", Wed: "Wednesday", Thu: "Thursday", Fri: "Friday", Sat: "Saturday", Sun: "Sunday" };
const HOUR_HEIGHT = 48; // px per hour

export function Calendar({ details, avoidDays }: { details: MeetingDetail[]; avoidDays: Day[] }) {
  const { blocks, unscheduled } = buildBlocks(details);
  const { first, last } = hourRange(blocks);
  const days = visibleDays(blocks);
  const hours = Array.from({ length: last - first }, (_, i) => first + i);
  const top = (minutes: number) => ((minutes - first * 60) / 60) * HOUR_HEIGHT;

  return (
    <div className="calendar" role="region" aria-label="Weekly schedule">
      <div className="cal-head" style={{ gridTemplateColumns: `64px repeat(${days.length}, 1fr)` }}>
        <div />
        {days.map((d) => (
          <div key={d} className={`cal-day${avoidDays.includes(d) ? " avoided" : ""}`}>
            <abbr title={DAY_NAMES[d]}>{d}</abbr>
          </div>
        ))}
      </div>
      <div className="cal-scroll">
        <div className="cal-body" style={{ gridTemplateColumns: `64px repeat(${days.length}, 1fr)`, height: hours.length * HOUR_HEIGHT }}>
          <div className="cal-hours">
            {hours.map((h) => <div key={h} className="cal-hour" style={{ top: top(h * 60) }}>{formatTime(h * 60)}</div>)}
          </div>
          {days.map((d) => (
            <div key={d} className={`cal-col${avoidDays.includes(d) ? " avoided" : ""}`} aria-label={DAY_NAMES[d]}>
              {hours.map((h) => <div key={h} className="cal-line" style={{ top: top(h * 60) }} />)}
              {blocks.filter((b) => b.day === d).map((b) => (
                <div
                  key={b.key} className="course-block"
                  style={{ top: top(b.start) + 2, height: Math.max(top(b.end) - top(b.start) - 4, 22), background: b.color.bg, borderLeftColor: b.color.accent }}
                  title={`${b.courseId} · ${b.component} · ${DAY_NAMES[d]} ${formatRange(b.start, b.end)}`}
                >
                  <div className="course-code">{b.courseId}</div>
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
