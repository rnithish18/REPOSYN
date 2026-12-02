# REPOSYN Implementation Plan

**Product:** REPOSYN – Agentic AI-Powered GitHub Repository Intelligence, Bug Detection & Software Optimization Platform  
**Tagline:** REPOSITORY INTELLIGENCE REWIRED. (`SCAN • ANALYZE • DETECT • EVOLVE`)  
**Workspace Root:** `REPOSYN_Project_Folder/` (containing `backend/`, `apps/web/`, `apps/vscode-extension/`, `docs/`, `assets/`, `infrastructure/`)

---

## 1. Inspection Summary

### Existing Assets & Starter Files
- **Documentation (`docs/01`–`docs/20`, `README.md`, `PROJECT-MANIFEST.md`):** Complete specification for architecture, 5 logical agents, 10 PostgreSQL tables, `/api/v1` REST contracts, security threat model, UI/UX brand tokens, 8-week roadmap, and evaluation strategy.
- **Branding (`assets/`):** `reposyn-project-cover.png` and `reposyn-wordmark.svg` defining the near-black/charcoal (`#090b0d`), electric orange (`#ff7a18`), neon lime (`#c7ff35`), clean white (`#f4f6f7`), and cool grey (`#aab2b9`) visual system, plus the circuit-folder emblem.
- **Starter Code:**
  - `backend/app/main.py` (minimal FastAPI `/` and `/api/v1/health` starter)
  - `backend/requirements-starter.txt` (unpinned dependency list)
  - `apps/web/src/services-api-example.ts` (minimal Axios health snippet)
  - `infrastructure/docker-compose.example.yml` (PostgreSQL 16 + Redis 7 template)
  - `.env.example`, `.gitignore`

### Gaps & Resolved Decisions
- Missing backend modular packages (`api`, `core`, `models`, `schemas`, `database`, `ingestion`, `parsing`, `indexing`, `agents`, `analysis`, `services`), Alembic setup, and backend test suite.
- Missing React/Vite/TypeScript frontend configuration, design system, authentication, and all 11 application views.
- Missing `apps/vscode-extension/` TypeScript extension and tests.
- Missing `infrastructure/docker-compose.yml` and `infrastructure/Dockerfile`.
- Environment specifics on current Windows host: Python 3.12.10 (`py -3.12`), Node v26.14.0, npm 11.21.3, Git 2.56.1, VS Code CLI (`code`), and PostgreSQL 17 service (`postgresql-x64-17`) are available; Docker and Ollama are not installed locally, and no `GROQ_API_KEY` is pre-set. See `ARCHITECTURE_DECISIONS.md` for how local persistence and inference provider fallbacks are handled cleanly without fabricating results.

---

## 2. Phased Delivery Plan

### Phase 1 — Project Foundation
- Set up `backend/.venv` on Python 3.12, install and pin compatible dependencies in `backend/requirements.txt`.
- Create modular FastAPI configuration (`app/core/config.py`, `security.py`, `logging.py`), database engine/session (`app/database/session.py`, `base.py`), Alembic setup, and all 10 SQLAlchemy models + Pydantic schemas.
- Implement JWT authentication (`POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`) with Argon2/bcrypt password hashing (via `pwdlib` / `passlib` / `bcrypt`) and user ownership enforcement.
- Enhance `/api/v1/health` with genuine DB/vector-store/provider readiness telemetry (without leaking secrets).
- Scaffold React + TypeScript + Vite + Tailwind CSS v4 frontend (`apps/web/`) with REPOSYN branding, custom SVG emblem/wordmark/favicon, router, auth state (Zustand), TanStack Query, and Axios client with bearer auth + error handling.
- Scaffold TypeScript VS Code extension (`apps/vscode-extension/`) with custom square icon, configuration settings, and initial `Analyze Current File` command.
- Create `infrastructure/docker-compose.yml` and `infrastructure/Dockerfile`.

### Phase 2 — GitHub Integration & Safe Ingestion
- Implement strict GitHub URL parser/validator (`https://github.com/<owner>/<repo>`), host allowlisting, and path-traversal protection.
- Implement GitHub REST integration (`httpx` async client + optional encrypted per-user/session token handling, rate-limit header awareness, branch listing, commit SHA lookup, tree retrieval, and bounded content fetch).
- Implement `.gitignore` + security file filtering (exclude `.git`, `node_modules`, `.venv`, build artifacts, binaries, `.env`, key files; enforce per-file size, total file count, and total byte budgets).
- Implement `POST /api/v1/repositories/connect`, `GET /api/v1/repositories`, `GET /api/v1/repositories/{id}`, `POST /api/v1/repositories/{id}/index` (`202 Accepted` background job or synchronous bounded option), and file-tree/source inspection endpoints.

### Phase 3 — Code Intelligence (Parsing & Dependency Graph)
- Implement Python AST parser (`backend/app/parsing/python_parser.py`) extracting modules, classes, functions, parameters, docstrings, decorators, imports, complexity hints, and exact `line_start`/`line_end`, while capturing syntax errors gracefully as parser warnings.
- Implement Tree-sitter JavaScript/JSX/TS parser (`backend/app/parsing/javascript_parser.py`) using `tree-sitter` + `tree-sitter-javascript` extracting functions, classes, methods, imports/exports, and line spans.
- Build NetworkX directed dependency graph (`backend/app/parsing/dependency_graph.py`) resolving internal relative/module imports vs external package imports, detecting cycles (`simple_cycles`), calculating in/out degree metrics, and persisting edges to PostgreSQL `dependencies` table.
- Expose `GET /api/v1/repositories/{id}/dependencies`, file/symbol metadata endpoints, and frontend Monaco Editor + `@xyflow/react` dependency visualizer.

### Phase 4 — RAG Pipeline & Grounded Chatbot
- Implement syntax-aware semantic code chunker (`backend/app/indexing/chunker.py`) splitting by class/function boundaries with fallback line-window chunking and SHA-256 content hashes.
- Implement embedding provider (`backend/app/indexing/embeddings.py`) using `sentence-transformers` when model weights are cached/available locally, with deterministic offline hashing/TF-IDF fallback or explicit status reporting if model download is unavailable in restricted environments.
- Implement ChromaDB persistent vector store (`backend/app/indexing/vector_store.py`) storing chunk vectors and metadata (`repo_id`, `branch`, `file_path`, `language`, `symbol`, `line_start`, `line_end`, `content_hash`) isolated per repository, mirrored with PostgreSQL `code_chunks` rows.
- Implement retrieval + repository-grounded chatbot (`POST /api/v1/repositories/{id}/chat`, `GET /api/v1/repositories/{id}/chat`) with prompt-injection delimiting, strict source citations (`file_path:line_start-line_end`), explicit "insufficient evidence" behavior, and persisted `chat_history`.

### Phase 5 — Five AI Agents & LangGraph Orchestration
- Define typed LangGraph `AnalysisState` (`backend/app/agents/state.py`) and strict Pydantic output schemas for all 5 agents.
- Implement unified configurable LLM provider (`backend/app/services/llm_provider.py`) supporting Groq API (`GROQ_API_KEY` or user runtime setting), local Ollama (`OLLAMA_BASE_URL`), and transparent deterministic-only fallback when no live LLM is configured.
- Implement five distinct agents with untrusted-data sandboxing delimiters and secret redaction:
  1. `repository_agent.py` — Repository Intelligence Agent (overview, entry points, modules, architecture summary, evidence references)
  2. `bug_agent.py` — Bug Hunter Agent (logical defects, boundary/None/exception/state risks, scanner correlation, minimal fix ideas)
  3. `security_agent.py` — Security Guardian Agent (secret redaction, injection/subprocess/crypto/deserialization review, scanner correlation)
  4. `test_agent.py` — Test Architect Agent (pytest / Vitest/Jest test plans, boundary/invalid/exception cases, fixtures/mocks, syntax check)
  5. `review_agent.py` — Code Review Agent (readability, duplication, cyclomatic/structural complexity, naming, docs, performance)
- Build LangGraph workflow (`backend/app/agents/orchestrator.py`) with `START -> load_context -> static_scans -> repository_agent -> [bug_hunter, security_guardian, test_architect, code_review] (parallel fan-out) -> validate_and_deduplicate -> persist_results -> END`, supporting timeouts, retry limits, per-agent `agent_runs` tracking, partial failure resilience, and job cancellation.

### Phase 6 — Deterministic Static Analysis, Test Generation & Code Review
- Implement `backend/app/analysis/static_analysis.py` running Ruff, Bandit, detect-secrets, and Semgrep (with safe temp workspace isolation, timeouts, and tool availability detection), plus AST/Tree-sitter structural complexity & duplicate-block analysis.
- Implement finding normalization, secret redaction (`backend/app/core/redaction.py`), and deduplication (`backend/app/analysis/findings.py`).
- Implement `POST /api/v1/repositories/{id}/analyze` (`202 Accepted`), `GET /api/v1/analysis/{job_id}`, `GET /api/v1/analysis/{job_id}/findings`, `PATCH /api/v1/findings/{finding_id}` (verification status workflow), `POST /api/v1/analysis/{job_id}/review`, `POST /api/v1/analysis/{job_id}/generate-tests`, `GET /api/v1/repositories/{id}/architecture`, and `GET /api/v1/repositories/{id}/report`.
- Validate generated Python tests with `ast.parse` and generated JavaScript tests with Tree-sitter/syntax validation without executing untrusted repo code on the API server.

### Phase 7 — Full Web Product & VS Code Extension Integration
- Complete all 11 Web UI pages with dark-first REPOSYN cyberpunk-developer styling:
  1. Landing Page (`/`): Hero ("Your Repository. Understood."), Connect GitHub CTA, Explore Demo (clearly labeled sample fixture), 5-agent showcase, workflow, security/privacy, stack, footer.
  2. Auth (`/login`, `/register`): Secure forms, validation, session handling.
  3. Dashboard (`/dashboard`): Real connected repos, indexed files, jobs, bug/security/test stats, recent activity, quick connect.
  4. Repository Explorer (`/explorer`, `/repositories/:id`): Repo/branch switcher, searchable file tree, Monaco source viewer, symbol inspector, import metadata, interactive `@xyflow/react` dependency graph.
  5. AI Agent Workspace (`/agents`): Live status (`waiting`, `queued`, `running`, `completed`, `completed_with_warnings`, `failed`, `cancelled`), duration, provider mode, detailed agent outputs.
  6. Bug Analysis (`/bugs`): Filterable findings, severity badges (text + icon), line ranges, evidence, reproduction scenario, suggested fix, confidence & verification status actions.
  7. Security Analysis (`/security`): Redacted evidence, scanner/rule tags, impact, remediation.
  8. Test Generation (`/tests`): Function selector, generated pytest/JS tests, edge/invalid/exception cases, syntax validation status, copy/export `.py`/`.test.js`.
  9. Code Review (`/review`): Separate defects vs maintainability/complexity/duplication/performance recommendations.
  10. Repository Chatbot (`/chat`): Grounded Q&A with clickable file/line citations and explicit uncertainty reporting.
  11. Analytics & Reports (`/analytics`) + Settings (`/settings`): Recharts visualizations from persisted job/finding data, JSON/Markdown report export, LLM provider & GitHub token settings.
- Complete VS Code Extension (`apps/vscode-extension/`) with all 6 commands, secure backend URL/token configuration, explicit consent prompt before workspace upload, Diagnostics integration, and REPOSYN Webview result panel.

### Phase 8 — Testing, Verification & Documentation
- Comprehensive `pytest` + `pytest-asyncio` backend suite covering auth, ownership, GitHub URL validation, file filtering, Python AST, Tree-sitter JS, dependency graphs & cycles, chunking & ChromaDB retrieval, static analysis & secret redaction, LangGraph orchestration & partial failures, API endpoints, edge cases (empty repo, syntax errors, oversized files, invalid URL, provider outage).
- Frontend tests (Vitest + React Testing Library) and production Vite build check (`npm run build`, `tsc --noEmit`).
- VS Code extension compilation (`tsc`) and automated tests.
- Live E2E verification starting backend and frontend, testing real workflows, updating `README.md`, `DEVELOPMENT_STATUS.md`, and `docs/13-setup-guide.md` if needed.
