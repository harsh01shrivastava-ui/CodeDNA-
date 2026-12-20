# CodeDNA

CodeDNA is a software repository analysis tool that examines source code to identify structural patterns, complexity, dependencies, code evolution, and technical debt.

## Modules

1. Repository Scanner (`app/scanner`)
2. Complexity Analyzer (`app/analyzer`)
3. Dependency Mapper (`app/graph`)
4. Git Evolution Analyzer (`app/evolution`)
5. Technical Debt Analyzer (`app/debt`)
6. Integration & Dashboard
   - Unified FastAPI Backend (`app/api`, `app/main.py`) — complete
   - React Dashboard — planned

## Tech Stack

- Python
- Abstract Syntax Trees (AST)
- NetworkX
- GitPython
- FastAPI / Pydantic / Uvicorn
- React (planned)

## Running Tests

Install development dependencies (includes `httpx` for FastAPI `TestClient`):

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
```

Run all unit and API integration tests:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Running the Local Backend API

Start the FastAPI server bound strictly to localhost:

```bash
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### Key Endpoints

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

### Optional Local Configuration

- `CODEDNA_ALLOWED_ROOTS` — Optional allowlist of directory roots separated by `os.pathsep` (`:` on macOS/Linux, `;` on Windows). When set, requests targeting paths outside these roots return HTTP `403`.
- `CODEDNA_CORS_ORIGINS` — Optional comma-separated list of allowed CORS origins (defaults to local React dev origins on ports `5173` and `3000`).

```

## Running the Local Backend API

Start the FastAPI server bound strictly to localhost:

```bash
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### Key Endpoints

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

### Optional Local Configuration

- `CODEDNA_ALLOWED_ROOTS` — Optional allowlist of directory roots separated by `os.pathsep` (`:` on macOS/Linux, `;` on Windows). When set, requests targeting paths outside these roots return HTTP `403`.
- `CODEDNA_CORS_ORIGINS` — Optional comma-separated list of allowed CORS origins (defaults to local React dev origins on ports `5173` and `3000`).