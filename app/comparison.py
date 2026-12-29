from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from time import perf_counter

from app.course_source import attach_saved_prereqs, build_courses
from app.evaluation import validate_schedule
from app.planning import PlanningInput
from app.rl.rewards import score_preferences
from app.rl_adapter import PlannerConfig, plan_with_config
from app.summary import build_summary, infeasible_credit_message, max_possible_credits, missing_prerequisites
from app.rl_live_catalog import ClassPathCatalogReader, ClassPathConfig
from csp_solver import solve

ROOT = Path(__file__).resolve().parent.parent


def _csp_selection(schedule, term, catalog):
    grouped = defaultdict(list)
    for entry in schedule["sections"]:
        cid, short_id = entry["course"], str(entry["section"])
        matches = [section["id"] for section in catalog[cid]["sections"]
                   if section["id"].rsplit("-", 1)[-1] == short_id]
        if len(matches) != 1:
            raise ValueError(f"Cannot resolve CSP section {cid} {short_id} uniquely.")
        grouped[cid].append(matches[0])
    return {"term": term, "selections": [
        {"course_id": cid, "section_ids": ids} for cid, ids in grouped.items()
    ]}


def _evaluate(schedule, request, catalog):
    report = validate_schedule(catalog, request, schedule)
    meetings = []
    try:
        for selection in schedule["selections"]:
            sections = {s["id"]: s for s in catalog[selection["course_id"]]["sections"]}
            for sid in selection["section_ids"]:
                section = sections[sid]
                if section["schedule_type"] == "unknown":
                    raise ValueError("Unknown meeting time")
                for meeting in section["meetings"]:
                    if section["schedule_type"] == "asynchronous":
                        continue
                    start, end = meeting["start"], meeting["end"]
                    if not start or not end or not meeting["days"]:
                        raise ValueError("Unknown meeting time")
                    to_minutes = lambda value: int(value[:2]) * 60 + int(value[3:5])
                    meetings.extend((day, to_minutes(start), to_minutes(end)) for day in meeting["days"])
        penalty, _ = score_preferences(meetings, request.prefs)
    except (KeyError, TypeError, ValueError):
        penalty = None
    return {"validation": report, "preference_penalty": penalty}


def _meeting_details(schedule, catalog):
    details = []
    for selection in schedule["selections"]:
        sections = {section["id"]: section for section in catalog[selection["course_id"]]["sections"]}
        for section_id in selection["section_ids"]:
            section = sections[section_id]
            details.append({"course_id": selection["course_id"], "section_id": section_id,
                            "component": section.get("type"),
                            "schedule_type": section.get("schedule_type", "unknown"),
                            "meetings": _with_dates(section)})
    return details


def _with_dates(section):
    """Meetings plus the first and last class dates from the source rows, so
    the web calendar can show real dates. Runtime meetings and source rows are
    both ordered by meeting_index."""
    meetings = deepcopy(section.get("meetings") or [])
    rows = (section.get("source_evidence") or {}).get("meetings") or []
    for meeting, row in zip(meetings, rows):
        meeting["start_date"] = row.get("start_date")
        meeting["end_date"] = row.get("end_date")
    return meetings


def compare_planners(request, *, reader=None, top_k=1):
    planning = PlanningInput.from_request(request)
    if reader is None:
        reader = ClassPathCatalogReader(ClassPathConfig.from_env(),
                                        data_dir=ROOT / "course_data" / "rl" / "scoped")
    start = perf_counter()
    catalog, source, raw = reader.load_catalog(planning.term, planning.required + planning.optional,
                                                include_raw=True)
    retrieval = perf_counter() - start

    # Skip both planners when the request can't add up to the minimum credits.
    possible = max_possible_credits(raw["courses"], planning.required + planning.optional)
    if possible < planning.min_credits:
        message = infeasible_credit_message(possible, planning.min_credits)
        empty_csp = {"schedules": [], "report": {"blocked": {}, "warnings": {}, "nodes_explored": 0,
                                                 "hit_node_limit": False, "skipped": message}}
        empty_rl = {"schedules": [], "report": {"planner": "maskable_ppo", "outcomes": [],
                                                "skipped": message}}
        return {"data": source, "timing_seconds": {"retrieval": retrieval, "csp": 0.0, "rl": 0.0},
                "csp": empty_csp, "rl": empty_rl,
                "summary": build_summary([], empty_csp["report"], empty_rl, infeasible=message)}

    csp_courses = build_courses(planning.term, deepcopy(raw["courses"]),
                                deepcopy(raw["sections"]), deepcopy(raw["meetings"]))
    attach_saved_prereqs(csp_courses, planning.term)
    prefs = {key: value for key, value in planning.prefs.items() if value not in (None, [])}
    start = perf_counter()
    csp_schedules, csp_report = solve(csp_courses, required=planning.required, optional=planning.optional,
                                       completed=planning.completed, min_credits=planning.min_credits,
                                       max_credits=planning.max_credits, prefs=prefs, top_k=top_k)
    csp_seconds = perf_counter() - start
    start = perf_counter()
    rl = plan_with_config(planning, catalog, top_k=top_k, config=PlannerConfig(
        checkpoint=ROOT / "models" / "best_model.zip", seed=7))
    rl_seconds = perf_counter() - start
    for row in csp_schedules:
        selection = _csp_selection(row, planning.term, catalog)
        row["evaluation"] = _evaluate(selection, planning, catalog)
        row["meeting_details"] = _meeting_details(selection, catalog)
    for row in rl["schedules"]:
        row["evaluation"] = _evaluate(row, planning, catalog)
        row["meeting_details"] = _meeting_details(row, catalog)
    return {"data": source, "timing_seconds": {"retrieval": retrieval, "csp": csp_seconds, "rl": rl_seconds},
            "csp": {"schedules": csp_schedules, "report": csp_report},
            "rl": rl,
            "summary": build_summary(csp_schedules, csp_report, rl, prereqs=missing_prerequisites(
                csp_courses, planning.completed,
                [cid for cid, why in (csp_report.get("blocked") or {}).items() if str(why).startswith("missing prereqs")]))}
