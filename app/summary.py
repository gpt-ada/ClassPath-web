"""Plain-English explanations of planner results, for the web UI.

The planners return detailed technical reports. These helpers turn them into
a few short sentences a student can read, so the frontend never has to
interpret raw report fields itself.
"""

from __future__ import annotations

import re

from csp_solver import check_prereq
from app.planning import normalize_course_id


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


def _join(items: list[str], word: str = "and") -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {word} {items[-1]}"


def _describe(expr) -> str:
    """Short label for one prerequisite option: 'CSCI 13500' or 'CSCI 13500 and MATH 15000'."""
    if isinstance(expr, str):
        return normalize_course_id(expr)
    if isinstance(expr, dict) and "all" in expr:
        return _join([_describe(e) for e in expr["all"]])
    if isinstance(expr, dict) and "any" in expr:
        return _join([_describe(e) for e in expr["any"]], "or")
    return str(expr.get("other", "another requirement")) if isinstance(expr, dict) else str(expr)


def _needs(expr, done: set[str]) -> tuple[list[str], list[list[str]]]:
    """What is still missing: plain courses, plus 'pick one' groups for OR rules."""
    if isinstance(expr, str):
        cid = normalize_course_id(expr)
        return ([] if cid in done else [cid]), []
    if not isinstance(expr, dict) or "other" in expr:
        return [], []  # not a course (e.g. placement exam): can't check here
    if "all" in expr:
        courses, choices = [], []
        for child in expr["all"]:
            c, ch = _needs(child, done)
            courses += [x for x in c if x not in courses]
            choices += ch
        return courses, choices
    if "any" in expr:
        children = expr["any"]
        if any(check_prereq(child, done) is True for child in children):
            return [], []
        if len(children) == 1:
            return _needs(children[0], done)
        return [], [[_describe(child) for child in children]]
    return [], []


def missing_prerequisites(courses: dict, completed, course_ids) -> list[dict]:
    """For each course the CSP blocked on prerequisites, list what is missing.

    Returns [{course, missing, choices, grade, message}], where missing are
    courses to add as completed and choices are 'one of' groups the student
    picks from."""
    done = {normalize_course_id(c) for c in completed}
    help_items = []
    for cid in course_ids:
        course = courses.get(cid) or {}
        prereq = course.get("prerequisites")
        if not isinstance(prereq, dict):
            continue
        tree = prereq if ("all" in prereq or "any" in prereq) else (course.get("llm_prerequisites") or {}).get("tree")
        if not tree:
            continue
        missing, choices = _needs(tree, done)
        if not missing and not choices:
            continue
        grade_match = re.search(r"\b([A-D][+-]?) or better", prereq.get("text") or "")
        grade = grade_match.group(1) if grade_match else None
        parts = missing + [f"one of {_join(group, 'or')}" for group in choices]
        message = f"{cid} requires {_join(parts)}" + (f" ({grade} or better)" if grade else "") + "."
        if missing:
            message += f" If you've taken {'it' if len(missing) == 1 and not choices else 'them'}, add {'it' if len(missing) == 1 and not choices else 'them'} as completed."
        help_items.append({"course": cid, "missing": missing, "choices": choices, "grade": grade, "message": message})
    return help_items


def explain_csp(schedules, report) -> str:
    if schedules:
        best = schedules[0]
        found = f"Found {len(schedules)} schedule{'s' if len(schedules) != 1 else ''}"
        return f"{found}. The best one has {_fmt(best.get('credits', 0))} credits."
    blocked = report.get("blocked") or {}
    if blocked:
        reasons = "; ".join(f"{cid}: {str(why).rstrip('. ')}" for cid, why in sorted(blocked.items()))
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
        readable = []
        for reason in prereqs:
            course, _, rest = reason.partition(" prerequisites: ")
            needed = [part.strip().removeprefix("missing ").strip() for part in rest.split(";") if part.strip()]
            readable.append(f"{course} needs {_join(needed)}" if needed else reason)
        return "Couldn't add a required course: " + "; ".join(readable) + "."
    if missing:
        return "Couldn't fit required course(s): " + ", ".join(missing) + "."
    shortfalls = [o["minimum_credit_shortfall"] for o in outcomes
                  if isinstance(o.get("minimum_credit_shortfall"), (int, float))
                  and o["minimum_credit_shortfall"] > 0]
    if shortfalls:
        return (f"Got within {_fmt(min(shortfalls))} credits of your minimum, then ran out of "
                "courses that fit. It picks one section at a time and can't undo a choice.")
    return "Tried several times but didn't finish a valid schedule."


def build_summary(csp_schedules, csp_report, rl, *, infeasible: str | None = None,
                  prereqs: list[dict] | None = None) -> dict:
    """status: both | csp_only | rl_only | none | infeasible

    With prereqs (from missing_prerequisites), planner lines about missing
    prerequisites are replaced by one plain sentence per course, and the list
    is returned so the UI can offer to add the missing courses."""
    if infeasible:
        return {"status": "infeasible", "headline": "This request can't be scheduled as written.",
                "csp": infeasible, "rl": infeasible, "prereqs": []}
    csp_ok, rl_ok = bool(csp_schedules), bool(rl.get("schedules"))
    status, headline = {
        (True, True): ("both", "Both planners found a schedule."),
        (True, False): ("csp_only", "The CSP planner found a schedule; the RL planner didn't."),
        (False, True): ("rl_only", "The RL planner found a schedule; the CSP planner didn't."),
        (False, False): ("none", "Neither planner found a schedule."),
    }[(csp_ok, rl_ok)]
    csp_text, rl_text = explain_csp(csp_schedules, csp_report), explain_rl(rl)
    prereqs = prereqs or []
    if prereqs:
        blocked_on_prereqs = {p["course"] for p in prereqs}
        names = _join(sorted(blocked_on_prereqs))
        if not csp_ok:
            csp_text = " ".join(p["message"] for p in prereqs)
        else:
            csp_text += f" It left out {names} because of missing prerequisites."
        rl_reasons = [reason for o in (rl.get("report") or {}).get("outcomes") or []
                      for reasons in (o.get("masked_reasons") or {}).values() for reason in reasons]
        if not rl_ok and any("prerequisites: missing" in r for r in rl_reasons):
            rl_text = f"Couldn't add {names} for the same reason."
        if status == "none":
            headline = f"You're missing prerequisites for {names}."
    return {"status": status, "headline": headline, "csp": csp_text, "rl": rl_text, "prereqs": prereqs}
