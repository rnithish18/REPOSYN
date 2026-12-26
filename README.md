<p align="center">
  <img src="assets/reposyn-wordmark.svg" alt="REPOSYN Logo" width="680" />
</p>

<p align="center">
  <strong>REPOSITORY INTELLIGENCE REWIRED.</strong><br />
  <code>SCAN • ANALYZE • DETECT • EVOLVE</code>
</p>

# REPOSYN

**Full project title:** REPOSYN – Agentic AI-Powered GitHub Repository Intelligence, Bug Detection & Software Optimization Platform

REPOSYN is an agentic software repository intelligence platform for developers and engineering teams. Connect a public or authorized GitHub repository (or a local VS Code workspace) to inspect architecture, extract Python AST & JavaScript Tree-sitter symbols, map module dependencies with NetworkX, run deterministic static analysis & security scanners, query your codebase with ChromaDB RAG, and orchestrate five specialized LangGraph AI agents.

<p align="center">
  <img src="assets/reposyn-project-cover.png" alt="REPOSYN Platform Overview" width="820" />
</p>

---

## Key Features

- **Authentication & Ownership Isolation:** Bcrypt password hashing, signed JWT sessions, Fernet-encrypted GitHub token storage, and strict per-user repository access control.
- **GitHub Repository Ingestion:** Host/URL validation, branch discovery, commit SHA tracking, `.gitignore`-aware filtering, binary/secret exclusion, and size/file-count safety limits.
- **Syntax-Aware Code Intelligence & Blast Radius:** Python `ast` and `tree-sitter-javascript` parsers extracting classes, functions, imports, and exact line ranges, paired with NetworkX dependency graphs, cycle detection, and interactive **Blast Radius** dependent graphs (`GET /api/v1/repositories/{id}/blast-radius`).
- **Evidence-Grounded RAG Chat:** Semantic code chunking indexed in ChromaDB with file and line citations—explicitly reporting when evidence is insufficient rather than fabricating answers.
- **Deterministic Static Analysis & Evidence Trail:** Integrated Ruff, Bandit, Semgrep, and `detect-secrets` pipelines with automated secret redaction across logs, prompts, and reports, plus **Evidence Trail** validation (`GET /api/v1/analysis/{job_id}/evidence-trail`) verifying every finding's commit SHA, file existence, and line bounds.
- **Test Generation, Proof Mode & Code Review:** Syntax-validated `pytest` and JavaScript test generation, **Proof Mode** reproducing-test execution (`POST /api/v1/analysis/{job_id}/findings/{finding_id}/prove`) strictly inside an isolated `--network=none` container with zero host secrets (fail-closed when Docker is unavailable), and structured maintainability reviews.
- **Web Dashboard & VS Code Extension:** Dark-first developer workspace with Monaco Editor, `@xyflow/react` dependency graphs, Recharts analytics, and native VS Code commands.

---

## Five Specialized AI Agents

Coordinated via **LangGraph** with typed shared state, Pydantic schema validation, timeouts, and partial-failure resilience:

1. **Repository Intelligence Agent** — Summarizes architecture, entry points, modules, dependencies, and answers codebase questions with retrieved citations.
2. **Bug Hunter Agent** — Investigates boundary conditions, `None`/null risks, exception handling, and suspicious state transitions with minimal fix ideas.
3. **Security Guardian Agent** — Reviews Bandit, Semgrep, and `detect-secrets` findings, injection vectors, unsafe subprocesses, and redacts sensitive values.
4. **Test Architect Agent** — Plans and generates unit tests for normal, boundary, invalid-input, and exception paths, validated via syntax checking without executing untrusted repo code on the API server.
5. **Code Review Agent** — Evaluates readability, duplication, cyclomatic complexity, naming, documentation gaps, and performance improvements separately from defects.

---

## High-Level Architecture

```text
React Web Dashboard (Vite + Tailwind + Monaco + React Flow)    VS Code Extension (TypeScript)
                        \                                              /
                         +-------------- REST API (/api/v1) ----------+
                                                 |
                                        FastAPI + Auth + RBAC
                                                 |
               +---------------------------------+---------------------------------+
               |                                 |                                 |
      GitHub / Workspace                 AST + Tree-sitter                 Ruff / Bandit /
       Safe File Filter                   + NetworkX Graph             Semgrep / detect-secrets
               |                                 |                                 |
               +----------------------+----------+---------------------------------+
                                      |
                           PostgreSQL + ChromaDB
                                      |
                         LangGraph 5-Agent Orchestrator
                       (Groq API / Local Ollama / Fallback)
```

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, React Router, Axios, Zustand, TanStack Query, Monaco Editor, Recharts, `@xyflow/react`, Framer Motion, Vitest |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, HTTPX, PyGithub, Cryptography, PyJWT, Bcrypt |
| **AI & RAG** | LangGraph, LangChain Core, Groq API, Ollama (local fallback), Sentence Transformers, ChromaDB |
| **Code Intelligence** | Python `ast`, `tree-sitter`, `tree-sitter-python`, `tree-sitter-javascript`, NetworkX |
| **Static Analysis** | Ruff, Bandit, Semgrep, `detect-secrets` |
| **Infrastructure** | PostgreSQL 16/17, Redis 7, Docker Compose |
| **VS Code** | VS Code Extension API, TypeScript |

---

## Installation & Quick Start

See [Setup and installation](docs/13-setup-guide.md) for full details.

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
# Edit .env with your DATABASE_URL, strong SECRET_KEY, and optional GROQ_API_KEY
```

### 2. Optional Infrastructure (PostgreSQL & Redis via Docker)
```powershell
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d --wait postgres
```

### 3. Run the FastAPI Backend (Python 3.12)
```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\activate
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
API endpoints: `http://localhost:8000`, OpenAPI docs: `http://localhost:8000/docs`, Health: `http://localhost:8000/api/v1/health`.

### 4. Run the React Web App
```powershell
cd apps/web
npm install
npm run dev
```
Web UI: `http://localhost:5173`.

### 5. Build & Test the VS Code Extension
```powershell
cd apps/vscode-extension
npm install
npm test
```
Available VS Code commands:
- `REPOSYN: Sign In` / `REPOSYN: Sign Out` / `REPOSYN: Check Backend Connection`
- `REPOSYN: Analyze Current File`
- `REPOSYN: Explain Selected Code`
- `REPOSYN: Find Potential Bugs`
- `REPOSYN: Generate Unit Tests`
- `REPOSYN: Review Current File`
- `REPOSYN: Analyze Workspace` (prompts explicit consent before uploading filtered files)

### 6. Run All Automated Test Suites
```powershell
# Backend (32 tests) + Ruff check
cd backend
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -v

# Web Frontend (5 tests + TypeScript + Vite build)
cd ..\apps\web
npm test
npm run build

# VS Code Extension (4 tests + TypeScript compile)
cd ..\vscode-extension
npm test
```

- **PostgreSQL & Docker Compose:** Start PostgreSQL on `5432` (or set `POSTGRES_PORT=5433` in `.env` when `5432` is busy) via `docker compose --env-file .env -f infrastructure/docker-compose.yml up -d --wait postgres`, then run `alembic upgrade head`.
- **Semgrep in Docker:** Run `docker run --rm --network=none -v "<repo>/infrastructure/semgrep-rules.yml:/rules.yml:ro" -v "<repo>/backend/app:/target/backend_app:ro" semgrep/semgrep semgrep --config /rules.yml --no-git-ignore --metrics=off /target`.
- **Proof Mode Sandbox:** Executes reproducing tests strictly inside `python:3.12-slim` with `--network=none --read-only --cap-drop=ALL --cpus=0.5 --memory=256m --pids-limit=64` and zero host secrets (fail-closed if Docker is unavailable).
- **Fix Preview:** Generates a unified-diff patch via `LLMProvider`, verifies Python (`.py`) fixes in a temporary copy using Docker Proof Mode (`Verified` only if the test passes, else `Unverified`; non-Python fixes are marked `"Unverified: automatic verification is only available for Python"`), and provides read-only **Copy patch** and **Download .patch** actions without applying or committing changes.
- **Scan Comparison & Health Score (0–100):** Diffs new, resolved, and unchanged findings between two different scans of a repository (returning `"Run another scan to compare"` when fewer than 2 scans exist) and computes a 0–100 health score (`100 - min(50, (10*critical + 5*high + 2*medium + 0.5*low + 0.1*info) / max(1, sqrt(files))) - min(25, 25 * complex_function_ratio) - min(25, 25 * untested_function_ratio)`) with a multi-scan trend chart in Analytics.
- **Dependency Vulnerability Scan:** Runs `pip-audit` on `requirements*.txt` and `npm audit` on `package-lock.json` inside `reposyn-dep-audit:latest` (`docker build -t reposyn-dep-audit:latest -f infrastructure/dep-audit.Dockerfile infrastructure`) and reports explicit status notices whenever a scan cannot run.
- **Read-Only Pull Request Review:** Fetches only changed files and diff hunks from a GitHub PR URL (`POST /api/v1/repositories/review-pr`), scopes LLM review agents and primary PR findings to lines overlapping changed hunks, and separates unchanged-code static issues into a collapsed `"Existing issues (not from this PR)"` section without commenting or writing to GitHub.

### 7. Quick Offline Demo Walkthrough
1. Start the backend (`uvicorn app.main:app --port 8000`) and web app (`npm run dev`).
2. Open `http://localhost:5173`, register an account, and sign in.
3. On the Dashboard, either connect a GitHub repository URL (`https://github.com/<owner>/<repo>`) or click **Load Sample Fixture** to index the built-in Python/JavaScript service locally.
4. Open **Explorer** to inspect Monaco source code, AST/Tree-sitter symbols, and the `@xyflow/react` dependency graph.
5. Open **AI Agents** (or click **Analyze** on the Dashboard) to watch the five LangGraph agents run alongside Ruff, Bandit, and `detect-secrets`.
6. Review results in **Bug Analysis**, **Security**, **Test Gen**, **Code Review**, **Repo Chat** (with file/line citations), and **Analytics & Reports** (JSON & Markdown export).

---

## Screenshots

| Landing | Dashboard |
|---|---|
| ![Landing](docs/screenshots/landing.png) | ![Dashboard](docs/screenshots/dashboard.png) |

| Repository Explorer | AI Agent Workspace |
|---|---|
| ![Explorer](docs/screenshots/explorer.png) | ![AI Agents](docs/screenshots/agents.png) |

| Bug Analysis | Security Analysis |
|---|---|
| ![Bug Analysis](docs/screenshots/bugs.png) | ![Security Analysis](docs/screenshots/security.png) |

| Repository Chatbot | Analytics & Reports |
|---|---|
| ![Repository Chatbot](docs/screenshots/chat.png) | ![Analytics](docs/screenshots/analytics.png) |

| Code Review & PR Review | Collaboration Hub |
|---|---|
| ![Code Review & PR Review](docs/screenshots/review.png) | ![Collaboration Hub](docs/screenshots/collaboration.png) |

---

## Known Limitations

- **Agent LLM Usage & Fallbacks:** All five agents (`repository_intelligence`, `bug_hunter`, `security_guardian`, `test_architect`, and `code_review`) plus the Repository Chatbot call `LLMProvider` when `GROQ_API_KEY` or local Ollama is configured; if neither is reachable, they fall back transparently to deterministic AST/static-scanner/retrieval outputs (`deterministic_only` / `retrieval_evidence_only`).
- **Groq Free-Tier Rate Limits:** Full five-agent scans and back-to-back multi-turn chat queries are constrained by Groq's per-minute token (TPM) and request (RPM) quotas. REPOSYN serializes Groq calls and retries with `RateLimitError` backoff, but large repositories or rapid consecutive runs may still experience slower completion or fallback under heavy rate limiting.
- **VS Code Extension GUI Verification:** Automated TypeScript compilation and unit tests (`apps/vscode-extension/npm test`, 4/4) run headlessly, while interactive Command Palette execution inside a VS Code Extension Development Host window was left for manual desktop verification.

---

## Development Status & Roadmap

- Live implementation tracking: [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md)
- Detailed build plan: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)
- Architecture decisions: [ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md)
- Release history: [CHANGELOG.md](CHANGELOG.md)
- Eight-week roadmap: [docs/15-roadmap.md](docs/15-roadmap.md)

### Documentation Index
1. [Project overview](docs/01-project-overview.md)
2. [Problem statement and objectives](docs/02-problem-and-objectives.md)
3. [Requirements and scope](docs/03-requirements-and-scope.md)
4. [System architecture](docs/04-system-architecture.md)
5. [Five AI agents](docs/05-ai-agents.md)
6. [Features and user journeys](docs/06-features-and-user-journeys.md)
7. [Technology stack](docs/07-technology-stack.md)
8. [Modules and implementation details](docs/08-modules.md)
9. [Database design](docs/09-database-design.md)
10. [API specification](docs/10-api-specification.md)
11. [Security and reliability](docs/11-security-and-reliability.md)
12. [UI/UX design system](docs/12-ui-ux-design.md)
13. [Setup and installation](docs/13-setup-guide.md)
14. [First milestone](docs/14-first-milestone.md)
15. [Eight-week roadmap](docs/15-roadmap.md)
16. [Testing and evaluation](docs/16-testing-and-evaluation.md)
17. [Deliverables and demonstration](docs/17-deliverables.md)
18. [Risks, limitations and future scope](docs/18-risks-and-future-scope.md)
19. [Folder structure](docs/19-folder-structure.md)
20. [Glossary and references](docs/20-glossary.md)

---

## Core Engineering & Security Principles
- Repository files are untrusted input—never executed on the main API server and always delimited as data in prompts.
- Findings are evidence-backed suggestions requiring developer verification; no automatic commits are made.
- Secret material is automatically redacted from logs, reports, and LLM context.
