"""Plain-English explanations of planner results, for the web UI.

The planners return detailed technical reports. These helpers turn them into
a few short sentences a student can read, so the frontend never has to
interpret raw report fields itself.
"""

from __future__ import annotations


def _fmt(credits: float) -> str:
    return f"{credits:g}"


def max_possible_credits(course_rows, course_ids) -> float:
    """Most credits the requested courses could add up to, from catalog rows
    (each row has course_id and credits_max). Unknown credits count as 0."""
    wanted = {cid.upper() for cid in course_ids}
    total = 0.0
    for row in course_rows:
        if str(row.get("course_id", "")).upper() in wanted:
            value = row.get("credits_max")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                total += float(value)
    return total


def infeasible_credit_message(max_credits_possible: float, min_credits: float) -> str:
    return (f"The courses you listed add up to at most {_fmt(max_credits_possible)} credits, "
            f"but you asked for at least {_fmt(min_credits)}. Add more optional courses "
            f"or lower your minimum credits.")


def explain_csp(schedules, report) -> str:
    if schedules:
        best = schedules[0]
        found = f"Found {len(schedules)} schedule{'s' if len(schedules) != 1 else ''}"
        return f"{found}. The best one has {_fmt(best.get('credits', 0))} credits."
    blocked = report.get("blocked") or {}
    if blocked:
        reasons = "; ".join(f"{cid}: {why}" for cid, why in sorted(blocked.items()))
        return f"Couldn't schedule some courses ({reasons})."
    if report.get("hit_node_limit"):
        return "Stopped searching before finding a schedule. Try fewer optional courses."
    return ("No combination of sections fits your credit range, times and days. "
            "Try allowing more days or a wider time window.")


def explain_rl(rl) -> str:
    schedules = rl.get("schedules") or []
    if schedules:
        return f"Found {len(schedules)} schedule{'s' if len(schedules) != 1 else ''}."
    outcomes = (rl.get("report") or {}).get("outcomes") or []
    if not outcomes:
        return "Did not run."

    missing = sorted({cid for o in outcomes for cid in (o.get("missing_required") or [])})
    prereqs = sorted({reason for o in outcomes
                      for reasons in (o.get("masked_reasons") or {}).values()
                      for reason in reasons if "prerequisites: missing" in reason})
    if prereqs:
        return "Couldn't add a required course: " + "; ".join(prereqs) + "."
    if missing:
        return "Couldn't fit required course(s): " + ", ".join(missing) + "."
    shortfalls = [o["minimum_credit_shortfall"] for o in outcomes
                  if isinstance(o.get("minimum_credit_shortfall"), (int, float))
                  and o["minimum_credit_shortfall"] > 0]
    if shortfalls:
        return (f"Got within {_fmt(min(shortfalls))} credits of your minimum, then ran out of "
                "courses that fit. It picks one section at a time and can't undo a choice.")
    return "Tried several times but didn't finish a valid schedule."


def build_summary(csp_schedules, csp_report, rl, *, infeasible: str | None = None) -> dict:
    """status: both | csp_only | rl_only | none | infeasible"""
    if infeasible:
        return {"status": "infeasible", "headline": "This request can't be scheduled as written.",
                "csp": infeasible, "rl": infeasible}
    csp_ok, rl_ok = bool(csp_schedules), bool(rl.get("schedules"))
    status, headline = {
        (True, True): ("both", "Both planners found a schedule."),
        (True, False): ("csp_only", "The CSP planner found a schedule; the RL planner didn't."),
        (False, True): ("rl_only", "The RL planner found a schedule; the CSP planner didn't."),
        (False, False): ("none", "Neither planner found a schedule."),
    }[(csp_ok, rl_ok)]
    return {"status": status, "headline": headline,
            "csp": explain_csp(csp_schedules, csp_report), "rl": explain_rl(rl)}
