import logging
import os
from contextlib import asynccontextmanager
from threading import Lock

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from app.config import export_supabase_env, get_settings
from app.schemas import PlanningRequest
from app.llm.constraint_extractor import extract_constraints
from app.scheduler import build_schedules
from app.comparison import compare_planners

# Uvicorn does not configure app loggers; without this, info logs are dropped.
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)
settings = get_settings()

_index_lock = Lock()


def ensure_embedding_index() -> None:
    """Build the semantic search index once if it doesn't exist yet.

    Called at startup and again before interpreting a request, so a model
    service that was down at startup doesn't need an app restart."""
    from app.rag.retriever import INDEX_PATH
    if INDEX_PATH.exists() or not settings.supabase_configured:
        return
    with _index_lock:
        if INDEX_PATH.exists():
            return
        from app.rag.embedding_index import build_embedding_index
        log.info("Building the course embedding index (first run only)...")
        build_embedding_index()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # One-time setup that used to run inside every /compare request.
    export_supabase_env(settings)
    if not settings.supabase_configured:
        log.warning("SUPABASE_URL/SUPABASE_KEY not set: /plan and /compare are unavailable; "
                    "/schedule uses course_data/*.json.")
    try:
        ensure_embedding_index()
    except Exception as error:  # Startup must not fail because a model is offline.
        log.warning("Embedding index not built yet (%s). Will retry on the next request.", error)
    yield


app = FastAPI(
    title="ClassPath API",
    description="AI-powered course scheduling assistant",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


# ---------------------------------------------------------------------------
# Request and response models

class ScheduleRequest(BaseModel):
    message: str = Field(min_length=1)

    @field_validator("message")
    @classmethod
    def limit_length(cls, value):
        if not value.strip():
            raise ValueError("Message cannot be blank.")
        if len(value) > settings.max_message_chars:
            raise ValueError(f"Message is longer than {settings.max_message_chars} characters.")
        return value


class CompareRequest(ScheduleRequest):
    top_k: int = Field(default=1, ge=1, le=3)


class ScheduleResponse(BaseModel):
    status: str
    constraints: PlanningRequest
    schedules: list = Field(default_factory=list)
    # Why courses were dropped (missing prereqs, not offered) and which
    # prereqs could not be verified. Empty until the solver runs.
    report: dict = Field(default_factory=dict)


class InterpretResponse(BaseModel):
    constraints: PlanningRequest


class PlanRequest(BaseModel):
    # Constraints from /interpret, possibly edited by the user in the UI.
    constraints: PlanningRequest
    top_k: int = Field(default=1, ge=1, le=3)


# ---------------------------------------------------------------------------
# Helpers

def _interpret(message: str) -> PlanningRequest:
    try:
        ensure_embedding_index()
    except Exception as error:
        raise RuntimeError("The course search index is not available yet.") from error
    return extract_constraints(message)


def _plan(constraints: PlanningRequest, top_k: int) -> dict:
    if not settings.supabase_configured:
        raise RuntimeError("Planner comparison needs SUPABASE_URL and SUPABASE_KEY.")
    return {"constraints": constraints.model_dump(), **compare_planners(constraints, top_k=top_k)}


def _run(step, *args):
    """Map errors to HTTP codes: bad input -> 422, unavailable services -> 503."""
    try:
        return step(*args)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


# ---------------------------------------------------------------------------
# Endpoints

@app.get("/health")
def health():
    return {
        "status": "ok",
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "supabase_configured": settings.supabase_configured,
    }


@app.post("/interpret", response_model=InterpretResponse)
def interpret(request: ScheduleRequest):
    """Step 1 for the web UI: natural language -> structured constraints.
    The UI shows these so the user can fix anything the model misread."""
    return InterpretResponse(constraints=_run(_interpret, request.message))


@app.post("/plan")
def plan(request: PlanRequest):
    """Step 2 for the web UI: constraints -> CSP and RL schedules, evaluated."""
    return _run(_plan, request.constraints, request.top_k)


@app.post("/compare")
def compare_schedule(request: CompareRequest):
    """Both steps in one call. Used by the Open WebUI pipe."""
    constraints = _run(_interpret, request.message)
    return _run(_plan, constraints, request.top_k)


@app.post("/schedule", response_model=ScheduleResponse)
def generate_schedule(request: ScheduleRequest):
    """CSP only, no RL. Works without Supabase by using course_data/*.json."""

    def step(message):
        constraints = extract_constraints(message)
        result = build_schedules(constraints)
        return ScheduleResponse(
            status="scheduled" if result["schedules"] else "no_valid_schedule",
            constraints=constraints,
            schedules=result["schedules"],
            report=result["report"],
        )

    return _run(step, request.message)
