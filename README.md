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

The live comparison needs a local `.env` containing
`CLASSPATH_SUPABASE_URL` and `CLASSPATH_SUPABASE_KEY` for the ClassPath
project, plus Ollama with the `qwen3:4b` and `nomic-embed-text` models.
Keep credentials out of version control. Start the API from the repository
root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` to use `/compare`. The Open WebUI Pipe in
`scripts/open_webui_classpath.py` can forward chat messages to that endpoint.
The live comparison reads course and section records from ClassPath Supabase
and uses the scoped catalog as its reviewed RL reference; `models/` supplies
the saved policy. The endpoint runs inference and does not train the model.

To run the tracked automated tests without live services:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_api.py tests/test_course_source.py tests/test_csp_solver.py tests/test_eval_bruteforce.py tests/test_eval_planners.py tests/test_prereq_checks.py tests/test_prereq_parser.py
```
