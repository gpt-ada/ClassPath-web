# ClassPath Web UI

A React + TypeScript frontend for ClassPath. Students describe the schedule they
want in a chat on the left; the schedule appears on a weekly calendar on the
right, with a **CSP | RL** toggle to compare the two planners. Arrows under the
calendar step through the weeks of the semester, with real dates under each
day; the calendar opens on the first week that has classes.

## Run it

Requires Node 20+.

```bash
cd web
npm install
cp .env.example .env     # points at the API on http://localhost:8000
npm run dev              # http://localhost:5173
```

Start the backend from the repository root in another terminal
(`python -m uvicorn app.api:app --port 8000`). The API allows
`http://localhost:5173` through `CORS_ORIGINS` by default.

### Demo mode (no backend needed)

Open `http://localhost:5173/?demo`, or set `VITE_DEMO_MODE=true`. The UI then
uses sample responses built from real ClassPath results, with a simple keyword
parser in place of the LLM. The three example prompts show each outcome:

| Example prompt | Result |
| --- | --- |
| Full-time Fall 2026 with CSCI 23500, no Fridays | CSP finds a schedule, RL doesn't |
| Just CSCI 23500 next fall (3–6 credits) | Both planners find a schedule |
| 12–15 credits but only one course | Can't be scheduled (credit check) |

Days to avoid are a **preference** in both planners (a scoring penalty, not a
rule), so a schedule can still use them when nothing better fits. The UI then
shows a warning above the calendar and marks those classes. In demo mode, try
"Fall 2026, 6 to 9 credits. I need CSCI 23500 and STAT 21300. No Tuesdays or
Thursdays.": CSCI 23500 moves to Mon/Wed, and STAT 21300 (only offered Tue/Thu)
triggers the warning.

When a course is left out for missing prerequisites, the reply names the
missing courses (e.g. "CSCI 23500 requires CSCI 13500, CSCI 15000 and MATH 15000
(C or better)") and offers **I've taken these**, which adds them as completed
and plans again. Try "Fall 2026, 3 to 6 credits. I need CSCI 23500." in demo mode.

In demo mode, a message without a credit range shows the "needs more info"
reply, and a message containing the word `offline` shows the error state.

## How it talks to the API

1. `POST /interpret` turns the message into constraints, shown in a confirm
   card the student can edit.
2. `POST /plan` (with `top_k: 3`) runs both planners on the confirmed
   constraints. The response's `summary` drives the chat reply and the
   calendar messages.

| UI state | Triggered by |
| --- | --- |
| Understanding | waiting on `/interpret` |
| Needs more info | `/interpret` returns 422 |
| Confirm / Edit | `/interpret` succeeds |
| Planning | waiting on `/plan` |
| Results, RL failed, can't schedule | `summary.status`: `both`, `csp_only` / `rl_only`, `none`, `infeasible` |
| Error with Try again | 503 or no connection; the request is kept for retry |

## Project layout

```
src/
  api/          types, API client, demo responses
  state/chat.ts chat state machine (useReducer)
  lib/calendar.ts  turns meeting times into calendar blocks
  components/   Header, ChatPanel, ConfirmCard, SchedulePanel, Calendar
```

## Scripts

- `npm run dev`: start the dev server
- `npm test`: unit tests (Vitest)
- `npm run build`: type-check and build to `dist/`
