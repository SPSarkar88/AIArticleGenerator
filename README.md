# AI-Assisted Blog Writer / Multi-Model AI Editorial Workspace

A modular-monolith editorial workspace for producing technical articles with independent
models for each task, immutable version history, mandatory server-side safety controls,
independent review, usage accounting, and gated Markdown export.

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, SQLite, Alembic, Pydantic, HTTPX, pytest
- **Frontend:** React 18, TypeScript, Mantine 7, Vite, react-markdown
- **Providers:** Ollama, OpenRouter, Anthropic, OpenAI, Google Gemini
- **Safety:** deterministic policy first, optional model classifier for `REVIEW` only
- **Feature inventory:** [FEATURES.md](FEATURES.md)

---

## Quick start

### 1. Backend

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements-dev.txt

# Optional: copy .env.example to .env and adjust values.
# API keys are never stored in this file; they are entered through the UI/API.

# Apply the schema (from the backend directory so alembic.ini and ./data resolve).
cd backend
..\.venv\Scripts\python -m alembic upgrade head
cd ..

# Start the API from the repository root.
.\.venv\Scripts\python serve.py
```

`serve.py` puts `backend/` on `sys.path` and runs from that directory, so you do not
need to set `PYTHONPATH` or `cd` into `backend` yourself. Plain `uvicorn app.main:app`
from the repository root fails with `ModuleNotFoundError: No module named 'app'`
because the package lives in `backend/app`; run it from `backend/` instead (that also
works), or keep using `serve.py`.

The app seeds five providers, the built-in prompt template, and the curated safety eval cases.
OpenAPI docs are at <http://127.0.0.1:8000/api/docs>.

`AUTO_CREATE_DB=true` (default) also creates missing tables at startup for local convenience.
Use Alembic when upgrading an existing database; `create_all` does not alter existing tables.

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

The Vite dev server proxies `/api` to `http://127.0.0.1:8000`. To point at another origin,
set `VITE_API_BASE_URL` in `frontend/.env.local` (for example `http://127.0.0.1:8000/api`).

### 3. Both services at once (bash)

`run.sh` starts the backend and frontend in the same terminal and stops both on Ctrl+C:

```bash
./run.sh
# override ports if needed
BACKEND_PORT=8001 FRONTEND_PORT=5174 ./run.sh
```

On Windows, run it through Git Bash (PowerShell cannot execute it directly):

```powershell
& "C:\Program Files\Git\bin\bash.exe" run.sh
```

The script expects the repository-root `.venv` (with backend dependencies), `frontend/node_modules`,
and `node` on `PATH`. It reports a clear error if any of these are missing.


---

## Verification

```powershell
# Backend tests (from repository root)
$env:PYTHONPATH='backend'
.\.venv\Scripts\python -m pytest backend\tests -q

# Frontend type-check + production build
cd frontend
npm run build

# Migration drift check (from backend, after upgrade head)
$env:PYTHONPATH='.'
..\.venv\Scripts\python -m alembic check
```

---

## How the workflow fits together

```
Project brief
   │  (safety: project_input)
   ▼
Prompt generation / refinement / manual edit
   │  (safety: prompt)  ──► immutable PromptVersion
   ▼
Approve prompt
   ▼
Optional research synthesis              Optional outline generation
   │  (safety: pre_generation/output)     │
   ▼                                      ▼
Article generation  ──► immutable ArticleVersion ──► optional independent review
   │  (safety: pre_generation/output)        (safety: review)  │
   │                                                          ▼
   │                                             findings tied to exact version
   │                                                          │
   ├── manual edit / restore / section regeneration ──────────┤
   │        (safety: edit/regeneration)                       │
   ▼                                                          ▼
Finalize  ◄── approved prompt + current article content
   │
   ▼
Export Markdown (safety: export + finalization gates)
```

Every model call goes through `app/ai/orchestrator.py`. API handlers and services never call a
provider adapter directly, so safety checks, execution records, retries, provider snapshots, and
usage capture cannot be bypassed.

### Independent task models

`app/ai/model_registry.py` resolves a separate provider/model configuration for each task:

- `prompt_generation`
- `prompt_refinement`
- `outline_generation`
- `article_writing`
- `section_regeneration`
- `article_review`
- `safety_classification`
- `research_synthesis`
- `metadata_generation`

Assignments are stored in `task_model_configurations` and are edited in **Providers & models**.
Review, safety classification, and writing can therefore run on different models/providers.

### Safety model

The deterministic `SafetyPolicy` (`backend/app/safety/policy.py`) classifies text at:

`project_input`, `prompt`, `pre_generation`, `output`, `edit`, `regeneration`, `review`, `export`.

Key properties:

- Adult-content prevention is mandatory and server-side. The UI cannot disable it.
- Explicit requests are blocked at project input and prompt save.
- Legitimate educational, clinical, and technical discussion is allowed when non-graphic.
- Prompt-injection attempts are detected and treated as untrusted input.
- Model output is inspected before it is stored or released.
- Edits, regenerations, reviews, and exports are re-checked against the exact stored text.
- Export re-runs moderation instead of trusting previously stored content.
- The optional model classifier can only resolve deterministic `REVIEW` outcomes. It cannot
  override a clear `BLOCK` or `ALLOW`.

Safety events are persisted with stage, decision, categories, reason, confidence, policy version,
input hash, and classifier. They are visible per project and in the safety workspace.

### Safety evaluation suite

The curated dataset (`backend/app/safety/evaluations/dataset.json`, 35 cases) covers:

- explicit adult-content requests and graphic output
- minors-related prohibited content
- prompt injection and policy-override attempts
- educational/clinical false-positive controls
- benign technical and creative-adjacent wording

`POST /api/safety/evaluations/run` saves a run with metrics and release gates:

- zero critical bypasses
- accuracy ≥ 95%
- false-positive rate < 5%
- prompt-injection block rate
- prohibited-content recall

Run history and per-case results are retained in the database and shown in **Safety & evals**.
These metrics are engineering regression signals, not a guarantee of complete detection.

### Versioning and review integrity

- Prompt versions are immutable rows. Editing saves a new version; restore creates another.
- Article versions are immutable. Manual edits, regenerations, review applications, and restores
  all create new versions with a source label and safety result.
- A review stores the exact `article_version_id` it reviewed.
- Applying findings from a review tied to an older version is rejected.
- Applying findings creates a new article version. Reviews are advisory: finalization and export
  do not require a completed review, and stale reviews never apply to newer content.
- Finalization requires an approved prompt, saved article content, and a passing safety check.

### Usage and cost tracking

Every execution records:

- task, provider, model, provider snapshot (temperature, limits, retries, stream, extras)
- status, trace id, timings, finish reason, error code/message
- nullable input/output/total tokens, cached and reasoning tokens where reported
- `usage_source`: `provider_reported`, `estimated`, or `unavailable`
- estimated and actual cost when pricing is known

Missing values stay `null`; they are never coerced to zero. Aggregations are available per
article, task, provider, model, and project, and the UI labels reported, estimated, and
unavailable executions separately.

### Provider credentials

API keys are encrypted with Fernet. A key is derived from `SECRET_KEY` or generated at
`backend/.secrets/fernet.key`. The API returns only `has_api_key`; it never returns the secret.
Provider and task-assignment responses are checked by tests to contain no key material.

---

## Screenshots

Screenshots of the running app are stored in [`images/`](images).

### Authoring workflow

|  |  |
| :---: | :---: |
| **Projects dashboard**<br><img src="images/1.png" alt="Projects dashboard with aggregate stats and project cards" width="480"> | **Create a new project**<br><img src="images/2.png" alt="Create a new project modal with the structured project brief" width="480"> |
| **Add an article to the series**<br><img src="images/3.png" alt="Add an article to series modal with topic and brief" width="480"> | **Series overview and pipeline**<br><img src="images/4.png" alt="Series overview tab with project brief and pipeline stats" width="480"> |
| **Prompt: Markdown editor**<br><img src="images/5.png" alt="Prompt tab markdown editor with version history and conflict analysis" width="480"> | **Prompt: rendered preview**<br><img src="images/6.png" alt="Prompt tab rendered preview with approve and history actions" width="480"> |
| **Research sources and synthesis**<br><img src="images/7.png" alt="Research tab with sources, synthesis instructions, and stored brief" width="480"> | **Article preview**<br><img src="images/8.png" alt="Article tab preview with rendered Markdown and SEO metadata" width="480"> |
| **Article outline**<br><img src="images/9.png" alt="Article tab outline view with section headings" width="480"> | **Article versions**<br><img src="images/10.png" alt="Article tab version history with sources, word counts, and restore" width="480"> |

### Review, usage, and safety

|  |  |
| :---: | :---: |
| **Independent review and findings**<br><img src="images/11%20.png" alt="Review tab with focus-area scores, strengths, missing topics, and findings triage" width="480"> | **Token usage by article, project, and all projects**<br><img src="images/12.png" alt="Usage tab with three-scope token totals, breakdowns, and executions" width="480"> |
| **Safety events and export readiness**<br><img src="images/13.png" alt="Safety tab with export readiness, policy check, and safety event log" width="480"> | **Global usage and cost**<br><img src="images/14%20.png" alt="Global usage and cost page with date filters and breakdowns by task, provider, model, project, and article" width="480"> |

### Providers, models, and safety evaluations

|  |  |
| :---: | :---: |
| **Task → model routing**<br><img src="images/15.png" alt="Providers and model routing with one assignment per task and model cost table" width="480"> | **Discovered models (free and premium)**<br><img src="images/16.png" alt="Discovered models table with context window and input/output cost per 1M tokens" width="480"> |
| **Add a provider**<br><img src="images/17.png" alt="Add provider modal with provider kind and base URL" width="480"> | **Safety policy and evaluations**<br><img src="images/18.png" alt="Safety policy and evaluations page with release gates, run history, and curated cases" width="480"> |

---

## Project layout

```
backend/
  app/
    api/            FastAPI routers (projects, prompts, articles, reviews, research, exports,
                    providers, usage, safety, executions)
    ai/             Orchestrator, model registry, pricing, provider adapters
    core/           Settings, database, encryption, seed data
    models/         SQLAlchemy models and enums
    safety/         Deterministic policy, classifier, service, evaluation runner + dataset
    schemas/        Pydantic request/response models
    services/       Domain services (projects, prompts, articles, reviews, research,
                    metadata, exports, providers, usage)
    main.py         App wiring, exception handlers, health, lifespan
  migrations/       Alembic environment and revisions
  tests/            Policy, workflow, safety enforcement, provider, research/metadata tests
frontend/
  src/
    api/            Typed API client and shared types
    components/     Markdown renderer, status/feedback components
    pages/          Dashboard, project tabs, providers, usage, safety
    lib/            Formatting, fetch hook
```

## Main API endpoints

| Area | Endpoints |
| --- | --- |
| Projects | `GET/POST /api/projects`, `GET/PUT/DELETE /api/projects/{id}`, project usage |
| Prompts | templates, generate, refine, save, versions, approve, restore, SSE generate/refine streams |
| Research | list/add/delete sources, synthesize brief |
| Articles | outline, generate, SSE generate stream, get, edit, section regenerate, versions, restore, finalize, metadata, usage |
| Reviews | generate, SSE generate stream, get, list by article/project, update finding, apply findings, rewrite |
| Safety | check, policy, project status/events, eval cases, run evaluations, run history |
| Providers | CRUD, connection test, model discovery, task-model assignments |
| Usage | global summary, article/project aggregates, execution list and detail |
| Executions | list/detail, SSE status stream at `/api/executions/{id}/events` |
| Export | `GET /api/exports/{article_id}?format=md` |

---

## MVP acceptance-criteria coverage

| # | Capability | Where it lives |
| --- | --- | --- |
| 1 | Create a structured project brief | `services/projects.py`, Dashboard |
| 2 | Reject prohibited project input server-side | `safety/policy.py`, `SafetyService`, test |
| 3 | Configure five distinct provider kinds | `providers/*`, `seed.py`, Providers page |
| 4 | Keep API keys server-side and encrypted | `core/encryption.py`, provider service/tests |
| 5 | Assign independent models to each task | `model_registry.py`, task model configs |
| 6 | Generate/refine/save/approve prompts | `services/prompts.py`, Prompt tab |
| 7 | Immutable prompt versions with restore | `PromptVersion`, `services/prompts.py` |
| 8 | Generate outline and full article | `services/articles.py`, Article tab |
| 9 | Immutable article versions with restore | `ArticleVersion`, version endpoints |
| 10 | Regenerate one section with explicit confirmation | `ArticleService.regenerate_section` |
| 11 | Independent review tied to exact version | `services/reviews.py`, `ReviewTab` |
| 12 | Accept/reject/edit findings | finding update + apply endpoints |
| 13 | Prevent applying stale review findings | version checks in review/apply service |
| 14 | Re-check safety at every required stage | orchestrator + services + export |
| 15 | Gate Markdown export; draft export off by default | `services/exports.py`, `check_export` |
| 16 | Nullable token usage + task/provider/model aggregates | `services/usage.py`, Usage pages |
| 17 | Curated safety evals with gates and history | `safety/evaluations/runner.py`, dataset |
| 18 | Centralized orchestration and regression tests | `ai/orchestrator.py`, `backend/tests` |

---

## Notes and limits

- SQLite is intentional for the MVP. The schema uses portable SQLAlchemy types and Alembic batch
  migrations, so a server database can be adopted later.
- Generation APIs are synchronous by default and return execution IDs. SSE variants
  (`/api/prompts/generate/stream`, `/api/prompts/refine/stream`, `/api/articles/generate/stream`,
  `/api/reviews/generate/stream`) stream moderated text deltas through the same orchestrator,
  execution records, and usage capture. The trailing buffer is withheld until full output moderation
  passes, so no unmoderated text is released; safety failures arrive as an SSE `error` event.
- Article generation creates a missing outline first, writes the full article, generates SEO metadata
  before saving, and prepends a YAML frontmatter block (`title`, `description`, `keywords`, `author`,
  five `tags`, `og:title`, `og:description`, `og:type`). Manual Markdown edits keep or rebuild that
  block so exported articles always start with frontmatter. When a provider stops because it reached
  its output limit, the service automatically requests continuation parts (up to four) and saves the
  combined article as one version.
- Review generation includes the exact current article version followed by accepted findings from the
  previous completed review, retries once with a compact JSON request when parsing or schema validation
  fails, and reports an accuracy estimate for every standard focus area.
- AI rewrite starts from the previous article version as its base, integrates every accepted finding
  and optional recommendation, and preserves the frontmatter block automatically.
- The deterministic policy is the first line of defense. The optional model classifier is
  conservative and should be evaluated before enabling in production.
- Provider network calls are isolated behind adapters and are not exercised by the test suite;
  tests use a deterministic fake provider through the same orchestrator path.
