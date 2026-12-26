# Changelog

All notable changes to REPOSYN are documented in this file.

## [2.0.0] - 2026-12-20

### REPOSYN v2.0 Platform Upgrade (`v2` branch)
- **Stage 1 — AI Auto-Fix Studio:** Extended `backend/app/services/fix_preview.py`, `FixPreviewResponse`, and `FindingCard.tsx` with Before/After Code comparison, Unified Diff, Copy Patch, and Download `.patch` actions, verified via Docker Proof Mode (`Verified` only when the Python test passes after the patch; non-Python fixes explicitly marked `"Unverified: automatic verification is only available for Python"`).
- **Stage 2 — Smart Pull Request Intelligence:** Extended `backend/app/services/pr_review.py` and `ReviewPage.tsx` with structured `PullRequestReviewSummary` (risk level, hunk counts, highlights), hunk-scoped LLM agent analysis so primary PR findings only include lines overlapping changed hunks, and a collapsed `"Existing issues (not from this PR)"` section for unchanged-code static findings without writing or commenting on GitHub.
- **Stage 3 — Repository Health Intelligence & Evolution Timeline:** Added `GitHubClient.fetch_commit_timeline`, `compute_evolution_timeline`, and `GET /api/v1/repositories/{repo_id}/evolution` with GitHub commit history, most-changed files, recurring-finding files, scan comparison (returning `"Run another scan to compare"` when fewer than 2 scans exist), and a calibrated 0–100 health score trend in `AnalyticsPage.tsx`.
- **Stage 4 — AI Architecture Generator:** Added `backend/app/services/architecture_diagram.py`, `GET /api/v1/repositories/{repo_id}/architecture-diagram`, and `ArchitectureDiagramView.tsx` in `ExplorerPage.tsx` with grounded frontend/backend/database/services layers, uncertain-edge marking, and SVG/PNG export.
- **Stage 5 — Upgrades to Existing Features:** Added Code Graph node search, cycle/high-risk filtering, and click-to-open-code in `DependencyGraphView.tsx`; RepoMind grounded docs & explain-function (`backend/app/services/repomind.py`, `ChatPage.tsx`); and Test Generator Pro coverage-gap detection, bug regression tests, and `--network=none` Docker sandbox runner (`backend/app/services/test_pro.py`, `TestsPage.tsx`).
- **Stage 6 — Security Attack Simulator:** Added `backend/app/services/attack_simulator.py` and `POST /api/v1/security/attack-simulator` running SQLi, XSS, and Weak Auth demonstrations strictly against bundled sample apps inside an isolated `--network=none` Docker container (`SecurityPage.tsx`).
- **Stage 7 — Collaboration Hub:** Added `Workspace`, `WorkspaceMember`, `FindingAssignment`, `FindingComment`, and `WorkspaceActivity` models (`0002_collaboration_hub.py`), RBAC-enforced `/api/v1/workspaces` endpoints (`backend/app/api/v1/collaboration.py`), and `CollaborationPage.tsx` (`/collaboration`).

## [1.1.0] - 2026-12-13

### Evidence Trail, Blast Radius, Proof Mode, Fix Preview & Hardening
- **Fix Preview:** Added `backend/app/services/fix_preview.py` and `POST /api/v1/analysis/{job_id}/findings/{finding_id}/fix-preview` to generate a unified-diff patch via `LLMProvider`, apply it in an isolated temporary copy, and re-run the Proof Mode test inside `--network=none` Docker (`Verified` only when the test passes, `Unverified` otherwise). Integrated into `FindingCard.tsx` and `BugsPage.tsx` with a read-only **Copy patch** button.
- **Scan Comparison & Health Score:** Added `backend/app/services/health_and_compare.py`, `GET /api/v1/repositories/{repo_id}/compare`, and `GET /api/v1/repositories/{repo_id}/health-score` to diff new/resolved/unchanged findings between two scans and compute a repository health score (with explicit formula and real scan-by-scan trend, zero placeholders) in `AnalyticsPage.tsx`.
- **Dependency Vulnerability Scan:** Added `backend/app/services/dependency_audit.py`, `infrastructure/dep-audit.Dockerfile`, `POST /api/v1/analysis/{job_id}/dependency-scan`, and UI controls in `SecurityPage.tsx` to run `pip-audit` on `requirements*.txt` and `npm audit` on `package-lock.json` inside an isolated Docker container and emit explicit status notices whenever a scan cannot run.
- **Pull Request Review:** Added `parse_github_pr_url` and `fetch_pull_request_review_data` in `backend/app/ingestion/github.py`, `backend/app/services/pr_review.py`, `POST /api/v1/repositories/review-pr`, and a read-only Pull Request Review panel in `ReviewPage.tsx` to analyze only changed PR files and diff hunks without writing or commenting on GitHub.
- **Evidence Trail (Item 7):** Added `backend/app/analysis/evidence_trail.py` and `GET /api/v1/analysis/{job_id}/evidence-trail` to validate every finding's commit SHA, indexed file existence, and 1-based line bounds with redacted source excerpts; integrated into `BugsPage.tsx`, `SecurityPage.tsx`, and `FindingCard.tsx`.
- **Blast Radius (Item 8):** Added `backend/app/parsing/blast_radius.py`, `GET /api/v1/repositories/{repo_id}/blast-radius`, and `BlastRadiusView.tsx` inside `ExplorerPage.tsx` to visualize direct/transitive file dependents and function call sites with `@xyflow/react`.
- **Proof Mode (Item 9):** Added `backend/app/services/proof_mode.py` and `POST /api/v1/analysis/{job_id}/findings/{finding_id}/prove` to generate reproducing tests and execute them strictly inside a fail-closed, secret-free `--network=none` Docker container (`--read-only`, `--cap-drop=ALL`, `--cpus=0.5`, `--memory=256m`, `--pids-limit=64`).
- **Reliability & UI Fixes:** Added single-request GitHub zipball archive fallback (`fetch_archive_files`) to avoid unauthenticated per-blob API rate limits, prevented `tree_sitter_javascript` false-positive syntax errors on TypeScript files, recovered orphaned `indexing`/`running` jobs on backend startup, added `backend/pyproject.toml` so full `ruff check .` passes with zero errors, and added a responsive mobile navigation drawer in `Layout.tsx`.
- **Tests:** Added `backend/tests/test_evidence_blast_proof.py` covering Evidence Trail, Blast Radius, Proof Mode fail-closed container constraints, and end-to-end API routes.

## [1.0.0] - 2026-12-02

### Phase 8 — Testing, Live E2E Verification & Delivery (Completed)
- Added `backend/tests/test_edge_cases_and_resilience.py` covering Groq/Ollama outage fallback without secret leakage, degraded DB health checks, and cross-user 403 isolation across repositories, jobs, findings, chat, and reports.
- Optimized `backend/app/indexing/embeddings.py` HuggingFace cache detection so offline servers fall back immediately without stalling requests on cold PyTorch imports.
- Cleaned unused imports across backend modules and verified zero Pyflakes warnings (`ruff check app tests --select F`) and zero high-severity Bandit hits (`bandit -r app -lll`).
- Ran live full-stack end-to-end verification against running `uvicorn` and `vite preview` servers covering health, auth, sample fixture indexing, dependency graph, grounded RAG chat, 5-agent LangGraph + Ruff/Bandit/`detect-secrets` job execution, secret redaction, Markdown report export, and analytics.
- Finalized `README.md`, `DEVELOPMENT_STATUS.md`, and `CHANGELOG.md` with demo instructions and setup details.

### Phase 7 — Full Web Dashboard & VS Code Extension Integration (Completed)
- Implemented VS Code backend endpoints (`backend/app/api/v1/vscode.py`): `/vscode/analyze-file`, `/vscode/find-bugs`, `/vscode/review-file`, `/vscode/explain`, `/vscode/generate-tests`, and `/vscode/analyze-workspace` (enforcing `consent_confirmed=true`).
- Added built-in Python/JS sample fixture repository (`backend/app/samples/sample_repo.py`) and `POST /api/v1/repositories/connect-sample` for offline verification.
- Built remaining Web UI pages (`BugsPage.tsx`, `SecurityPage.tsx`, `TestsPage.tsx`, `ReviewPage.tsx`, `AnalyticsPage.tsx` with Recharts, `FindingCard.tsx`) and connected `DashboardPage.tsx` to real `/analytics/summary` metrics; removed placeholder routes.
- Completed VS Code extension (`apps/vscode-extension`) with all 6 commands, `Sign In`/`Sign Out` secret storage, VS Code Diagnostics publishing, XSS-safe Webview results panels (`src/panels/resultsPanel.ts`), and explicit modal consent before uploading workspace files.
- Verified with backend `pytest` (`23/23`), frontend `vitest` (`4/4`) + Vite build, and VS Code extension `npm test` (`4/4` + `tsc`).

### Phase 6 — Deterministic Static Analysis, Security, Review & Reporting (Completed)
- Implemented isolated parallel static scanner engine (`backend/app/analysis/static_analysis.py`) running Ruff, Bandit, `detect-secrets`, and optional Semgrep inside sanitized temporary directories with strict timeouts and version metadata.
- Enhanced `redact_secrets()` (`backend/app/core/redaction.py`) to catch prefixed credential assignments (`DB_PASS`, `AWS_SECRET`, `API_KEY`, etc.) and updated `/api/v1/health` scanner binary resolution (`backend/app/api/v1/health.py`).
- Added `backend/app/services/report_service.py` and wired `POST /api/v1/analysis/{job_id}/review`, `POST /api/v1/analysis/{job_id}/generate-tests`, `GET /api/v1/repositories/{id}/architecture`, `GET /api/v1/repositories/{id}/report` (JSON & Markdown), and `GET /api/v1/analytics/summary`.
- Added short-circuit backoff for unavailable local Ollama checks (`backend/app/services/llm_provider.py`).
- Verified with backend `pytest` (`20/20`) including real Ruff/Bandit/`detect-secrets` scans and secret redaction verification.

### Phase 5 — Five AI Agents & LangGraph Orchestration (Completed)
- Defined typed shared LangGraph `OrchestratorState` and Pydantic schemas (`backend/app/agents/state.py`) plus untrusted-data prompt framing (`backend/app/agents/prompts.py`).
- Implemented all five specialized agents: `repository_agent.py`, `bug_agent.py`, `security_agent.py`, `test_agent.py` (with `ast.parse`/Tree-sitter syntax validation via `test_validation.py`), and `review_agent.py`.
- Implemented LangGraph `StateGraph` orchestrator (`backend/app/agents/orchestrator.py`) with parallel fan-out, per-agent timeout/error isolation, cancellation checks, `AgentRun` telemetry, and finding deduplication (`backend/app/analysis/findings.py`).
- Added `/api/v1/repositories/{id}/analyze`, `/repositories/{id}/jobs`, `/analysis/{job_id}`, `/analysis/{job_id}/cancel`, `/analysis/{job_id}/findings`, `/analysis/{job_id}/tests`, and `PATCH /findings/{finding_id}`.
- Built `apps/web/src/pages/AgentsPage.tsx` for real-time job and per-agent status tracking; converted `backend/requirements.txt` to UTF-8.
- Verified with backend `pytest` (`18/18`) and frontend `vitest` (`3/3`) + Vite build.

### Phase 4 — RAG Pipeline & Grounded Repository Chatbot (Completed)
- Added syntax-aware semantic code chunker (`backend/app/indexing/chunker.py`) preserving symbol names, exact line spans, SHA-256 content hashes, and secret redaction.
- Implemented embedding generator (`backend/app/indexing/embeddings.py`) supporting Sentence Transformers (`all-MiniLM-L6-v2`) with deterministic offline fallback and identifier tokenization.
- Added ChromaDB persistent vector store (`backend/app/indexing/vector_store.py`) with repository-isolated hybrid vector + keyword retrieval.
- Implemented unified `LLMProvider` (`backend/app/services/llm_provider.py`) supporting Groq API, local Ollama fallback, and transparent retrieval-only mode.
- Added grounded chatbot service (`backend/app/services/chat_service.py`) and `/api/v1/repositories/{id}/chat` endpoints with untrusted-context delimiting, insufficient-evidence detection, clickable citations, and PostgreSQL `chat_history` persistence.
- Built `apps/web/src/pages/ChatPage.tsx` and verified with backend `pytest` (`15/15`) and frontend `vitest` (`3/3`) + Vite build.

### Phase 3 — Code Parsing & Dependency Intelligence (Completed)
- Added Python AST parser (`backend/app/parsing/python_parser.py`) extracting classes, methods, functions, args, decorators, imports, complexity scores, and syntax error warnings.
- Added Tree-sitter JavaScript/JSX parser (`backend/app/parsing/javascript_parser.py`) extracting classes, methods, functions, arrow functions, ESM/CommonJS imports, exports, complexity, and syntax error warnings.
- Added NetworkX dependency graph builder (`backend/app/parsing/dependency_graph.py`) resolving internal relative/module imports vs external packages, detecting circular import cycles, and persisting edges to PostgreSQL.
- Wired parsing and graph generation into `repository_loader.py` and exposed `GET /api/v1/repositories/{id}/dependencies` and `GET /api/v1/repositories/{id}/symbols`.
- Added Symbol Inspector panel and `@xyflow/react` Dependency Graph visualizer (`DependencyGraphView.tsx`) to `ExplorerPage.tsx`.
- Verified with backend `pytest` (`12/12`) and frontend `vitest` (`3/3`) + Vite build.

### Phase 2 — GitHub Integration & Safe Ingestion (Completed)
- Added strict GitHub HTTPS URL and branch validation (`backend/app/ingestion/github.py`) with async GitHub REST metadata, branch, recursive tree, and blob fetching plus rate-limit/timeout/error mapping.
- Implemented `.gitignore`-aware safe file filtering, path traversal validation, secret-file/binary/lock exclusion, and file/total size caps (`backend/app/ingestion/file_filter.py`).
- Added background repository indexing (`backend/app/ingestion/repository_loader.py`) and ownership-enforced `/api/v1/repositories/*` endpoints (`connect`, `list`, `get`, `branch`, `index`, `files`, `files/content`, `delete`).
- Connected Dashboard repository management and created `ExplorerPage.tsx` with searchable file tree, branch selector, and Monaco Editor code viewer.
- Verified with backend `pytest` (`8/8`) and frontend `vitest` (`3/3`) + Vite build.

### Phase 1 — Project Foundation (Completed)
- Inspected starter specification (`docs/01`–`docs/20`), brand assets (`assets/`), and starter code.
- Created `IMPLEMENTATION_PLAN.md`, `ARCHITECTURE_DECISIONS.md`, `DEVELOPMENT_STATUS.md`, and `CHANGELOG.md`; updated `README.md` with relative asset/doc links and setup instructions.
- Added `infrastructure/docker-compose.yml` and `infrastructure/Dockerfile`.
- Implemented backend core config, bcrypt/JWT/Fernet security, secret redaction filter, all 10 SQLAlchemy ORM models, Alembic migration `0001_initial_schema`, `/api/v1/health`, and `/api/v1/auth/*` endpoints.
- Built React + TypeScript + Vite + Tailwind CSS v4 web foundation (`apps/web`) with REPOSYN branding, Landing page, Auth pages, Demo fixture preview, Protected Dashboard, and Provider Settings.
- Built VS Code extension skeleton (`apps/vscode-extension`) with `Analyze Current File` and `Check Backend Connection` commands plus tests.
- Verified with `pytest` (`4/4`), `vitest` (`3/3`), `tsc -b && vite build`, `alembic upgrade head`, and extension `npm test` (`2/2`).
