"""Plain-English summaries, the credit pre-check, and RL model caching."""

import os

from app.comparison import compare_planners
from app.rl_adapter import _MODEL_CACHE, cached_model
from app.schemas import PlanningRequest
from app.summary import build_summary, explain_csp, explain_rl, max_possible_credits


ROWS = [{"course_id": "CSCI 23500", "credits_max": 3}, {"course_id": "MATH 15500", "credits_max": 4},
        {"course_id": "CSCI 99999", "credits_max": None}]


def test_max_possible_credits_counts_only_requested_courses():
    assert max_possible_credits(ROWS, ["CSCI 23500"]) == 3
    assert max_possible_credits(ROWS, ["CSCI 23500", "MATH 15500", "CSCI 99999"]) == 7


class FakeReader:
    def load_catalog(self, term, course_ids, include_raw=False):
        return {}, {"data_source": "test"}, {"courses": ROWS[:1], "sections": [], "meetings": []}


def test_impossible_credit_request_skips_planners_with_clear_message():
    request = PlanningRequest(term="2026-fall", required=["CSCI 23500"],
                              completed=["CSCI 13500", "CSCI 15000", "MATH 15000"],
                              min_credits=12, max_credits=15)
    result = compare_planners(request, reader=FakeReader())
    assert result["summary"]["status"] == "infeasible"
    assert "at most 3 credits" in result["summary"]["csp"]
    assert "at least 12" in result["summary"]["csp"]
    assert result["csp"]["schedules"] == [] and result["rl"]["schedules"] == []
    assert result["timing_seconds"]["rl"] == 0.0


def test_summary_when_only_csp_succeeds():
    rl = {"schedules": [], "report": {"outcomes": [
        {"minimum_credit_shortfall": 5.0, "missing_required": [], "masked_reasons": {}},
        {"minimum_credit_shortfall": 2.0, "missing_required": [], "masked_reasons": {}}]}}
    summary = build_summary([{"credits": 13}], {}, rl)
    assert summary["status"] == "csp_only"
    assert summary["csp"] == "Found 1 schedule. The best one has 13 credits."
    assert "within 2 credits" in summary["rl"]


def test_rl_explains_missing_prerequisite():
    rl = {"schedules": [], "report": {"outcomes": [{"masked_reasons": {
        "0": ["episode has terminated", "CSCI 23500 prerequisites: missing MATH 15000"]}}]}}
    assert explain_rl(rl) == "Couldn't add a required course: CSCI 23500 needs MATH 15000."


def test_csp_explains_blocked_courses():
    text = explain_csp([], {"blocked": {"CSCI 23500": "missing prereqs: MATH 15000"}})
    assert "CSCI 23500: missing prereqs: MATH 15000" in text


def test_rl_model_is_loaded_once(tmp_path):
    _MODEL_CACHE.clear()
    checkpoint = tmp_path / "model.zip"
    checkpoint.write_bytes(b"x")
    loads = []

    def loader(path, env, device):
        loads.append(path)
        return object()

    first = cached_model(checkpoint, env="env", loader=loader)
    second = cached_model(checkpoint, env="env", loader=loader)
    assert first is second and len(loads) == 1

    # A replaced model file is picked up without restarting.
    os.utime(checkpoint, ns=(1, 1))
    third = cached_model(checkpoint, env="env", loader=loader)
    assert third is not first and len(loads) == 2
    _MODEL_CACHE.clear()


def test_meeting_details_include_class_dates():
    from app.comparison import _meeting_details
    catalog = {"CSCI 23500": {"sections": [{
        "id": "S1", "type": "lecture", "schedule_type": "scheduled",
        "meetings": [{"days": ["Tue", "Thu"], "start": "08:30", "end": "09:45"}],
        "source_evidence": {"meetings": [{"meeting_index": 0, "start_date": "2026-08-28", "end_date": "2026-12-21"}]},
    }]}}
    details = _meeting_details({"selections": [{"course_id": "CSCI 23500", "section_ids": ["S1"]}]}, catalog)
    assert details[0]["meetings"] == [{"days": ["Tue", "Thu"], "start": "08:30", "end": "09:45",
                                       "start_date": "2026-08-28", "end_date": "2026-12-21"}]


REAL_235 = {"CSCI 23500": {"prerequisites": {"all": ["CSCI 13500", "CSCI 15000", "MATH 15000"],
                                             "text": "CSCI 13500 and CSCI 15000 and MATH 15000, all with a C or better."}}}


def test_missing_prerequisites_lists_courses_and_grade():
    from app.summary import missing_prerequisites
    [item] = missing_prerequisites(REAL_235, ["CSCI 15000"], ["CSCI 23500"])
    assert item["missing"] == ["CSCI 13500", "MATH 15000"] and item["choices"] == [] and item["grade"] == "C"
    assert item["message"] == ("CSCI 23500 requires CSCI 13500 and MATH 15000 (C or better). "
                               "If you've taken them, add them as completed.")


def test_or_rules_become_pick_one_groups():
    from app.summary import missing_prerequisites
    courses = {"CSCI 13500": {"prerequisites": {"all": ["CSCI 12700", {"any": ["MATH 12500", "MATH 15000"]}], "text": ""}}}
    [item] = missing_prerequisites(courses, ["CSCI 12700"], ["CSCI 13500"])
    assert item["missing"] == [] and item["choices"] == [["MATH 12500", "MATH 15000"]]
    assert item["message"] == "CSCI 13500 requires one of MATH 12500 or MATH 15000."
    assert missing_prerequisites(courses, ["CSCI 12700", "MATH 15000"], ["CSCI 13500"]) == []


def test_summary_uses_plain_prerequisite_sentences():
    from app.summary import missing_prerequisites
    prereqs = missing_prerequisites(REAL_235, [], ["CSCI 23500"])
    rl = {"schedules": [], "report": {"outcomes": [{"masked_reasons": {"0": [
        "CSCI 23500 prerequisites: missing CSCI 13500; missing CSCI 15000; missing MATH 15000"]}}]}}
    blocked = {"blocked": {"CSCI 23500": "missing prereqs: CSCI 13500 and CSCI 15000 and MATH 15000, all with a C or better."}}
    summary = build_summary([], blocked, rl, prereqs=prereqs)
    assert summary["headline"] == "You're missing prerequisites for CSCI 23500."
    assert summary["csp"].startswith("CSCI 23500 requires CSCI 13500, CSCI 15000 and MATH 15000 (C or better).")
    assert summary["rl"] == "Couldn't add CSCI 23500 for the same reason."
    assert summary["prereqs"][0]["missing"] == ["CSCI 13500", "CSCI 15000", "MATH 15000"]


def test_blocked_reason_has_no_doubled_punctuation():
    text = explain_csp([], {"blocked": {"CSCI 23500": "missing prereqs: MATH 15000, with a C or better."}})
    assert text.endswith("C or better).") and ".)" not in text
