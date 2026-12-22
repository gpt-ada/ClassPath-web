"""End-to-end tests for /schedule that need neither Ollama nor Supabase.

The LLM step (extract_constraints) is replaced with a function returning a
hand-written PlanningRequest, so these tests exercise the API -> CSP path.
"""

import pytest
from fastapi.testclient import TestClient

import app.api as api
from app.schemas import PlanningRequest
from app.rag.course_resolver import CourseResolver


def fake_extractor(request_dict):
    return lambda message: PlanningRequest.model_validate(request_dict)


@pytest.fixture
def client():
    return TestClient(api.app)


def test_schedule_returns_top3_from_csp(client, monkeypatch):
    monkeypatch.setattr(api, "extract_constraints", fake_extractor({
        "term": "2026-fall",
        "required": ["CSCI 23500", "CSCI 26000", "MATH 15500"],
        "optional": ["CSCI 26500", "STAT 21300"],
        "completed": ["CSCI 12700", "CSCI 13500", "CSCI 15000",
                      "CSCI 16000", "MATH 15000"],
        "min_credits": 12, "max_credits": 16,
        "prefs": {"earliest_start": "10:00", "avoid_days": ["Fri"]},
    }))
    res = client.post("/schedule", json={"message": "anything"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "scheduled"
    assert 1 <= len(body["schedules"]) <= 3
    scores = [s["score"] for s in body["schedules"]]
    assert scores == sorted(scores)
    for s in body["schedules"]:
        assert 12 <= s["credits"] <= 16
        courses = {e["course"] for e in s["sections"]}
        assert {"CSCI 23500", "CSCI 26000", "MATH 15500"} <= courses
        # avoid_days preference: no Friday meetings expected in this case
        assert not any("Fri" in t for e in s["sections"] for t in e["times"])


def test_missing_prereq_gives_no_schedule_with_reason(client, monkeypatch):
    monkeypatch.setattr(api, "extract_constraints", fake_extractor({
        "term": "2026-fall", "required": ["CSCI 33500"], "completed": [],
        "min_credits": 0, "max_credits": 18,
    }))
    body = client.post("/schedule", json={"message": "x"}).json()
    assert body["status"] == "no_valid_schedule"
    assert body["schedules"] == []
    assert "CSCI 33500" in body["report"]["blocked"]


def test_unknown_term_is_422(client, monkeypatch):
    monkeypatch.setattr(api, "extract_constraints", fake_extractor({
        "term": "2030-fall", "required": ["CSCI 23500"],
        "min_credits": 0, "max_credits": 18,
    }))
    res = client.post("/schedule", json={"message": "x"})
    assert res.status_code == 422
    assert "2030-fall" in res.json()["detail"]


def test_resolver_falls_back_to_json_when_supabase_down(monkeypatch):
    def broken_loader():
        raise RuntimeError("project paused")
    monkeypatch.setattr("app.rag.course_resolver.load_courses", broken_loader)
    resolver = CourseResolver()
    assert resolver.resolve("csci 235") == "CSCI 23500"
    assert resolver.resolve("MATH 155") == "MATH 15500"

def test_latest_end_preference_reaches_solver(client, monkeypatch):
    seen = {}

    def spy_solve(courses, **kwargs):
        seen.update(kwargs["prefs"])
        return [], {"blocked": {}, "warnings": {}}

    monkeypatch.setattr("app.scheduler.solve", spy_solve)
    monkeypatch.setattr(api, "extract_constraints", fake_extractor({
        "term": "2026-fall", "required": ["CSCI 23500"],
        "min_credits": 0, "max_credits": 18,
        "prefs": {"latest_end": "18:00", "avoid_days": ["Fri"]},
    }))
    body = client.post("/schedule", json={"message": "x"}).json()
    assert body["constraints"]["prefs"]["latest_end"] == "18:00"
    assert seen == {"latest_end": "18:00", "avoid_days": ["Fri"]}


def test_bad_latest_end_is_rejected():
    with pytest.raises(ValueError):
        PlanningRequest.model_validate({
            "term": "2026-fall", "min_credits": 0, "max_credits": 18,
            "prefs": {"latest_end": "6 PM"},
        })


def test_scheduler_fetches_only_requested_courses(monkeypatch):
    import app.scheduler as sch
    seen = {}
    real = sch.get_courses

    def spy(term, course_ids=None):
        seen["ids"] = course_ids
        return real(term, course_ids)

    monkeypatch.setattr(sch, "get_courses", spy)
    sch.build_schedules(PlanningRequest.model_validate({
        "term": "2026-fall", "required": ["CSCI 235"], "optional": ["STAT 21300"],
        "completed": ["CSCI 13500", "CSCI 15000", "MATH 15000"],
        "min_credits": 0, "max_credits": 18,
    }))
    assert seen["ids"] == frozenset({"CSCI 23500", "STAT 21300"})


# --- Endpoints added for the web UI -------------------------------------------

from app.config import Settings

PLAN = {
    "term": "2026-fall", "required": ["CSCI 23500"], "optional": [],
    "completed": ["CSCI 13500", "CSCI 15000", "MATH 15000"],
    "min_credits": 0, "max_credits": 18,
}


def with_supabase(monkeypatch):
    monkeypatch.setattr(api, "settings", Settings.from_env(env_file=None, environ={
        "SUPABASE_URL": "https://test.supabase.co", "SUPABASE_KEY": "k"}))


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert "supabase_configured" in body


def test_interpret_returns_editable_constraints(client, monkeypatch):
    monkeypatch.setattr(api, "ensure_embedding_index", lambda: None)
    monkeypatch.setattr(api, "extract_constraints", fake_extractor(PLAN))
    res = client.post("/interpret", json={"message": "Fall 2026, CSCI 235"})
    assert res.status_code == 200
    assert res.json()["constraints"]["required"] == ["CSCI 23500"]


def test_plan_uses_edited_constraints_and_top_k(client, monkeypatch):
    with_supabase(monkeypatch)
    seen = {}

    def fake_compare(constraints, top_k):
        seen["required"], seen["top_k"] = constraints.required, top_k
        return {"csp": {"schedules": []}, "rl": {"schedules": []}, "timing_seconds": {}}

    monkeypatch.setattr(api, "compare_planners", fake_compare)
    edited = {**PLAN, "required": ["CSCI 23500", "CSCI 26000"]}
    res = client.post("/plan", json={"constraints": edited, "top_k": 3})
    assert res.status_code == 200
    assert seen == {"required": ["CSCI 23500", "CSCI 26000"], "top_k": 3}
    assert res.json()["constraints"]["required"] == ["CSCI 23500", "CSCI 26000"]


def test_plan_without_supabase_is_503(client, monkeypatch):
    monkeypatch.setattr(api, "settings", Settings.from_env(env_file=None, environ={}))
    res = client.post("/plan", json={"constraints": PLAN})
    assert res.status_code == 503


def test_plan_rejects_top_k_out_of_range(client):
    assert client.post("/plan", json={"constraints": PLAN, "top_k": 10}).status_code == 422


def test_compare_still_works_for_open_webui(client, monkeypatch):
    with_supabase(monkeypatch)
    monkeypatch.setattr(api, "ensure_embedding_index", lambda: None)
    monkeypatch.setattr(api, "extract_constraints", fake_extractor(PLAN))
    monkeypatch.setattr(api, "compare_planners",
                        lambda constraints, top_k: {"csp": {}, "rl": {}, "top_k": top_k})
    body = client.post("/compare", json={"message": "x"}).json()
    assert body["top_k"] == 1 and body["constraints"]["term"] == "2026-fall"


def test_llm_outage_is_503(client, monkeypatch):
    from app.llm.client import LLMError

    def down(message):
        raise LLMError("Could not reach the language model service.")

    monkeypatch.setattr(api, "ensure_embedding_index", lambda: None)
    monkeypatch.setattr(api, "extract_constraints", down)
    res = client.post("/interpret", json={"message": "x"})
    assert res.status_code == 503


def test_overlong_or_blank_message_is_422(client):
    assert client.post("/interpret", json={"message": "x" * 5000}).status_code == 422
    assert client.post("/interpret", json={"message": "   "}).status_code == 422


def test_cors_allows_local_frontend(client):
    res = client.options("/plan", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == "http://localhost:5173"
