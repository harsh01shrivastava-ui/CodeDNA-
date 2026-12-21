# CodeDNA

CodeDNA is an intelligent source-code analysis and repository intelligence platform that examines local repositories for structure, complexity, dependencies, Git evolution, and technical debt.

## Modules

1. **Repository Scanner** (`app/scanner`) — Recursive traversal, ignored-directory pruning, extension/language detection, and graceful path/permission error handling.
2. **Complexity Analyzer** (`app/analyzer`) — AST-based Python line metrics, function/class/method discovery, McCabe cyclomatic complexity, and configurable thresholds.
3. **Dependency Mapper** (`app/graph`) — AST import extraction, internal/external/unresolved classification, NetworkX directed graph, circular dependency detection, and highly connected module analysis.
4. **Git Evolution Analyzer** (`app/evolution`) — GitPython commit history, additions/deletions/churn, contributor activity, UTC daily timeline, and hotspot detection.
5. **Technical Debt Analyzer** (`app/debt`) — Reuses Modules 2 & 3 to detect complexity/length/size issues, exact and near-duplicate code, heuristic unused imports, actionable recommendations, and an explainable 0–100 debt score.
6. **Integration & Dashboard** (`app/api`, `app/main.py`, `frontend/`) — Unified local FastAPI backend with background job polling and a responsive React + TypeScript dashboard.

## Tech Stack

**Backend**
- Python 3.15
- Abstract Syntax Trees (`ast`)
- NetworkX
- GitPython
- FastAPI, Pydantic v2, Uvicorn
- `unittest` + `httpx` (dev dependency for FastAPI `TestClient`)

**Frontend**
- React 19 + TypeScript + Vite 6
- Tailwind CSS v4 (dark mode default with light/dark theme toggle)
- Recharts (data visualizations)
- React Flow (`@xyflow/react`) (interactive dependency graph)
- Lucide React (icons)

## Dashboard Features

- **Overview** — Key repository KPIs, language distribution, line breakdown, health alerts, and top technical debt findings.
- **Complexity** — Function/method/class counts, complexity distribution histogram, searchable/sortable table with Complex & Long filters, and syntax-error reporting.
- **Dependencies** — Interactive directed React Flow graph with circular dependency highlighting, cycle selector, node inspector, search, isolated/cycle-only toggles, minimap, third-party & stdlib panels, highly connected modules, and unresolved imports.
- **Git Evolution** — Commit/churn/hotspot KPIs, daily timeline chart, contributor chart, most-modified & hotspot files, recent commits, graceful no-history handling, and documented limitations.
- **Technical Debt** — Explainable 0–100 score, grade/rating, exact backend formula, severity & category charts (count or points), filterable findings table with recommendations and related locations, and limitations.
- **File Explorer** — Unified cross-module file view merging scan, complexity, dependency, Git evolution, and debt records with a detailed per-file inspector.
- **Background Jobs & Sync Mode** — Defaults to background jobs (`/api/v1/jobs`) with live stage progress polling and recent job reopening, plus a toggle for synchronous execution (`/api/v1/analyze`).

## Supported Repository Inputs

All analysis endpoints and the dashboard input bar accept **either**:

1. **Local repository path** — e.g. `.` or `/path/to/local/repo`
2. **Public GitHub HTTPS URL** — e.g. `https://github.com/owner/repository` or `https://github.com/owner/repository.git`

```json
{ "repository_path": "/path/to/local/repo" }
```

```json
{ "repository_path": "https://github.com/owner/repository" }
```

### GitHub URL Security & Limitations

- Only **public** repositories hosted on `https://github.com` are supported (private repositories, non-HTTPS URLs, embedded credentials, custom ports, arbitrary hosts, query strings, fragments, and sub-paths like `/tree/main` are rejected).
- GitHub URLs are cloned in full (without `--depth`) into an isolated temporary directory so **Git Evolution** can analyze commit history, and the temporary directory is automatically removed after analysis finishes (including on failure).
- Ambient `GH_TOKEN` / `GITHUB_TOKEN` variables are stripped and interactive Git prompts are disabled.
- Large repositories or slow connections may take longer to clone or hit `CODEDNA_CLONE_TIMEOUT_SECONDS` (default: `120` seconds). Background Job mode (`POST /api/v1/jobs`) is recommended for remote repositories.
- `CODEDNA_ALLOWED_ROOTS` continues to restrict **local** filesystem paths without blocking validated public GitHub HTTPS URLs.

## Running Locally (Two Terminals)

### Terminal 1 — Start the FastAPI Backend

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### Terminal 2 — Install & Start the React Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` in your browser. Vite proxies `/api` and `/health` requests to `http://127.0.0.1:8000` automatically.

## Running Tests & Builds

### Backend Tests

Install development dependencies (includes `httpx` for FastAPI `TestClient`):

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
```

Run all unit and API integration tests:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

### Frontend Type-Check & Production Build

```bash
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

## API Endpoints

- `GET /health` — Service liveness check
- `POST /api/v1/analyze` — Unified analysis across all five modules (or a subset via `include_modules`)
- `POST /api/v1/scan` — Repository Scanner only
- `POST /api/v1/complexity` — Complexity Analyzer
- `POST /api/v1/dependencies` — Dependency Mapper
- `POST /api/v1/evolution` — Git Evolution Analyzer
- `POST /api/v1/debt` — Technical Debt Analyzer
- `POST /api/v1/jobs` — Queue a background analysis job (`202 Accepted`)
- `GET /api/v1/jobs` — List recent background jobs
- `GET /api/v1/jobs/{job_id}` — Poll job status and current stage
- `GET /api/v1/jobs/{job_id}/result` — Fetch completed job result

## Deploying on Vercel (Single Project)

CodeDNA deploys both the React + Vite frontend (`frontend/dist`) and FastAPI backend (`api/index.py`) inside **one Vercel project** on the same origin:

- `/api/*`, `/health`, `/docs`, and `/openapi.json` route to `api/index.py` (FastAPI).
- All other routes serve the built React SPA from `frontend/dist`.
- `.python-version` pins Python **`3.12`** (verified compatible with all pinned wheels in `requirements.txt`).
- `vercel.json` builds `frontend/` via `cd frontend && npm ci && npm run build` and sets `maxDuration: 60` on `api/index.py`.

### Deployment Steps

1. Import the GitHub repository (`https://github.com/harsh01shrivastava-ui/CodeDNA-`) into Vercel.
2. Keep the **Root Directory** as `.` (Vercel reads `vercel.json` automatically).
3. *(Optional)* Add environment variables in **Project Settings → Environment Variables**:
   - `GITHUB_TOKEN` — Optional server-side GitHub token (raises GitHub REST API rate limits from 60 to 5,000 req/hr and enables per-commit file churn stats on up to 15 recent commits; never exposed to the browser).
   - `CODEDNA_MAX_ARCHIVE_BYTES`, `CODEDNA_MAX_EXTRACTED_BYTES`, `CODEDNA_MAX_EXTRACTED_FILES`, `CODEDNA_MAX_SINGLE_FILE_BYTES`, `CODEDNA_EXECUTION_BUDGET_SECONDS` — Optional archive/time safety limits.
   - `CODEDNA_GITHUB_API_MAX_COMMITS`, `CODEDNA_GITHUB_API_DETAIL_COMMITS` — Optional GitHub REST API evolution caps.
4. Click **Deploy**.

### Serverless vs. Local Mode Differences

| Feature | Local (`uvicorn` + Vite) | Vercel Serverless (`VERCEL=1`) |
| :--- | :--- | :--- |
| Local filesystem paths | Enabled (with optional `CODEDNA_ALLOWED_ROOTS`) | Disabled (`400 LOCAL_PATHS_UNSUPPORTED_ON_SERVERLESS`) |
| Background Jobs (`/api/v1/jobs`) | Enabled (default in UI) | Disabled (`501 JOB_MODE_UNAVAILABLE_SERVERLESS`); UI switches to Sync |
| Public GitHub HTTPS URLs | Full `git clone` via GitPython | Safe tarball download + GitHub REST API evolution fallback (no `git` binary needed) |
| `/tmp` cleanup | Always deleted after analysis | Always deleted after analysis |

## Optional Environment Configuration

**Backend**
- `CODEDNA_ALLOWED_ROOTS` — Optional allowlist of directory roots separated by `os.pathsep` (`:` on macOS/Linux, `;` on Windows). Requests targeting local paths outside these roots return HTTP `403` (validated public GitHub HTTPS URLs are still allowed).
- `CODEDNA_CLONE_TIMEOUT_SECONDS` — Optional low-speed timeout in seconds for cloning public GitHub repositories (default: `120`).
- `CODEDNA_CORS_ORIGINS` — Optional comma-separated list of allowed CORS origins (defaults to local React dev origins on ports `5173` and `3000`).

**Frontend**
- `VITE_API_BASE_URL` — Optional API base URL override when not using Vite's dev proxy (see `frontend/.env.example`).


**Frontend**
- `VITE_API_BASE_URL` — Optional API base URL override when not using Vite's dev proxy (see `frontend/.env.example`).