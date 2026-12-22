# ClassPath

ClassPath compares constraint satisfaction and reinforcement learning for
one-semester course scheduling. A natural-language request is interpreted and
resolved to courses, then the CSP and trained RL policy produce schedules.
An independent evaluator checks the returned schedules and scores preferences.

## Repository organization

- `app/api.py` exposes the scheduling and comparison endpoints.
- `app/llm/` interprets requests and parses prerequisite text.
- `app/rag/` retrieves and resolves relevant courses.
- `app/scheduler.py`, `app/course_source.py`, and `csp_solver.py` prepare and
  solve the CSP scheduling problem.
- `app/rl/` contains the RL environment, action masks, observations, policy,
  rewards, training, and validation. `app/rl_adapter.py` connects the saved
  policy to planning requests; `app/rl_data.py` prepares its course records.
- `app/comparison.py` runs both planners, while `app/evaluation/` validates
  schedules and evaluates degree progress. `app/planning.py` and
  `app/schemas.py` provide shared planning structures and request formats.
- `course_data/` holds the original Fall 2026 and Spring 2027 course datasets.
  `course_data/parsed/` contains saved CSP prerequisite checklists, and
  `course_data/rl/scoped/` contains the reviewed RL catalog, prerequisite
  rules, section records, meeting times, and integrity manifest.
- `models/` contains the trained RL checkpoint and its inference metadata.
- `scripts/` contains the Open WebUI connector, evaluation and prerequisite
  tools, course scraper, and SQL preparation script.
- `tests/` contains automated tests and the prerequisite evaluation answer key;
  `conftest.py` configures tests to use local course data.
- `results/` contains saved CSP and LLM evaluation results and ablations.
- `archive/supabase/` preserves historical schema, import, and verification
  files for reference.

## Running the comparison

Install the dependencies with Python 3.12:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-comparison.txt
```

Copy `.env.example` to `.env` and fill it in. The live comparison needs:

- `SUPABASE_URL` and `SUPABASE_KEY` for any Supabase project that uses the
  schema in `archive/supabase/schema.sql` (the older `CLASSPATH_SUPABASE_URL`
  and `CLASSPATH_SUPABASE_KEY` names still work).
- A language model. By default this is local Ollama with the `qwen3:4b` and
  `nomic-embed-text` models. To use a hosted OpenAI-compatible API such as
  Groq instead, set `LLM_PROVIDER=openai`, `LLM_BASE_URL`, `LLM_MODEL` and
  `LLM_API_KEY` (see `.env.example`).

Keep credentials out of version control. Start the API from the repository
root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

On macOS or Linux:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-comparison.txt
.venv/bin/python -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` to try the endpoints:

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Shows which model provider is configured and whether Supabase is set. |
| `POST /interpret` | `{"message": ...}` → structured constraints the user can review and edit. |
| `POST /plan` | `{"constraints": ..., "top_k": 1-3}` → CSP and RL schedules with evaluation. |
| `POST /compare` | `/interpret` and `/plan` in one call; used by the Open WebUI Pipe. |
| `POST /schedule` | CSP only; works without Supabase using `course_data/*.json`. |

`/plan` and `/compare` responses include a `summary` with plain-English
results for the UI (`status`: `both`, `csp_only`, `rl_only`, `none` or
`infeasible`, plus a `headline` and one sentence per planner). Requests whose
courses can't reach the minimum credits return `infeasible` right away
without running the planners. The RL model is loaded once and reused.

Web frontends listed in `CORS_ORIGINS` may call the API. The Open WebUI Pipe
in `scripts/open_webui_classpath.py` forwards chat messages to `/compare`.
The live comparison reads course and section records from Supabase and uses
the scoped catalog as its reviewed RL reference; `models/` supplies the saved
policy. The endpoint runs inference and does not train the model. The
embedding index is built once at startup if it is missing.

## Web UI

A React frontend lives in `web/`: chat on the left, weekly calendar on the
right, with a CSP | RL toggle. See [web/README.md](web/README.md). To try it
without the backend, run `cd web && npm install && npm run dev` and open
`http://localhost:5173/?demo`.

To run the automated tests without live services:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests
```
