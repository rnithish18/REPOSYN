# REPOSYN Architecture Decisions

This document records engineering decisions made during implementation, especially where practical constraints, security controls, or gaps in the starter documentation require explicit choices.

---

## ADR-001: Project Working Root inside Nested Folder
- **Context:** Opening the workspace places us in `C:\Users\rdars\Downloads\REPOSYN_Project_Folder`, whose sole child is `REPOSYN_Project_Folder\` containing `README.md`, `docs/`, `assets/`, `backend/`, `apps/`, `infrastructure/`, `.env.example`, and `.gitignore`.
- **Decision:** Treat `REPOSYN_Project_Folder/` (the folder containing `README.md` and `docs/`) as the authoritative project root rather than moving or duplicating existing documentation/assets out of it.
- **Reason:** Preserves existing relative asset/doc links and follows the requirement not to alter or delete existing documentation unnecessarily.

## ADR-002: Relational Database Configuration (PostgreSQL Primary + Local Development Fallback)
- **Context:** The documentation specifies PostgreSQL as the relational source of truth (`DATABASE_URL=postgresql+psycopg://reposyn:localpassword@localhost:5432/reposyn`) with Alembic migrations. On developer machines without Docker or pre-provisioned PostgreSQL roles, initial startup or automated tests can fail if PostgreSQL credentials differ.
- **Decision:**
  1. Target PostgreSQL (`psycopg` v3 + SQLAlchemy 2.x + Alembic) as the primary configured production/docker database, using portable SQLAlchemy column types (UUID strings / JSON / DateTime with timezone) that migrate cleanly on PostgreSQL 16/17.
  2. Support `DATABASE_URL` via `.env` / environment variables; configure isolated temporary SQLite for automated `pytest` unit/integration tests and provide an optional local SQLite development URL (`sqlite+pysqlite:///./reposyn_dev.db`) only if explicitly configured when PostgreSQL credentials are unavailable.
- **Reason:** Guarantees zero-friction reproducible testing while keeping PostgreSQL + Alembic as the true relational architecture.

## ADR-003: Dual-Mode Inference & Transparent Fallback (Groq / Ollama / Deterministic Analysis)
- **Context:** Hosted inference (`GROQ_API_KEY`) and local Ollama may not be configured on every machine or during CI/offline grading. The specification strictly forbids fake AI conversations or simulated scan findings.
- **Decision:**
  1. Build a unified `LLMProvider` service supporting **Groq** (`groq` SDK / REST via `httpx`), **Ollama** (`http://localhost:11434/api/chat`), and per-request/session user-configured provider headers (never persisted in plaintext logs or exposed in API errors).
  2. When neither Groq nor Ollama is available, each of the 5 LangGraph agents still executes its deterministic tool pipeline (AST/Tree-sitter symbol extraction, NetworkX dependency metrics, ChromaDB/lexical retrieval, Ruff/Bandit/detect-secrets/Semgrep, complexity/duplication checks, syntax validation) and returns `provider_mode="deterministic_only"` with explicit notice that LLM synthesis requires configuring Groq or Ollama.
- **Reason:** Never fabricates AI claims or fake findings, preserves partial value offline, and cleanly demonstrates real 5-agent LangGraph orchestration as soon as an API key or Ollama model is configured.

## ADR-004: Static Analysis Tool Execution & Windows Compatibility
- **Context:** Ruff, Bandit, detect-secrets, and Semgrep are specified in `backend/requirements-starter.txt`. Semgrep CLI binaries historically have limited native Windows support depending on package version.
- **Decision:** Implement isolated subprocess wrappers in `backend/app/analysis/static_analysis.py` that execute each installed scanner against sanitized temporary copies of filtered repository files with strict timeouts, capture tool versions, and degrade cleanly with explicit warning metadata (`tool_unavailable` / `completed_with_warnings`) if a given scanner binary is unsupported or missing in the host OS.
- **Reason:** Prevents platform-specific binary gaps from crashing the entire analysis pipeline while surfacing real tool availability transparently.

## ADR-005: `test_suggestions` Relational Schema Extension
- **Context:** `docs/09-database-design.md` shows `test_suggestions` with `finding_id`, whereas `Test Architect Agent` (`docs/05-ai-agents.md`) and `POST /api/v1/analysis/{job_id}/generate-tests` also generate unit tests for repository functions without an associated bug finding.
- **Decision:** Keep `finding_id` as an optional nullable foreign key on `test_suggestions`, and add `job_id`, `repo_id`, `file_path`, `function_name`, `test_plan_json`, `edge_cases_json`, and `created_at`.
- **Reason:** Supports both defect-targeted regression tests and general repository test generation within one consistent schema.

## ADR-006: Demo Mode Separation
- **Context:** The landing page includes an "Explore Demo" CTA, while strict engineering rules prohibit presenting fake/hardcoded data as real analysis results.
- **Decision:** Provide an explicitly badged **Demo Snapshot** mode backed by a real deterministic local sample repository fixture (`backend/app/samples/demo_repo/`) analyzed by our actual AST, NetworkX, and static-analysis pipeline—or clearly marked `[DEMO FIXTURE]`—never mixing synthetic numbers into a user's authenticated dashboard metrics.
- **Reason:** Gives evaluators instant product exploration without violating the no-fake-data invariant.

## ADR-007: Non-Execution of Untrusted Repository Tests
- **Context:** Security requirements strictly forbid executing untrusted repository code or generated tests on the main API server.
- **Decision:** Validate generated Python tests using `ast.parse` (and check import/pytest structure) and JavaScript tests using Tree-sitter syntax error checks (`has_error`), returning `validation_status` (`syntax_valid` / `syntax_invalid`) without running `pytest` or `node` against untrusted code on the API host.
- **Reason:** Satisfies syntax verification while eliminating RCE risk on the application server.
