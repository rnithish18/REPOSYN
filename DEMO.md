# REPOSYN Demo Guide

This guide walks through running REPOSYN locally and demonstrating its core workflows.

## 1. Prerequisites

- Python 3.12 (`backend/.venv`)
- Node.js 20+ (`apps/web`, `apps/vscode-extension`)
- Optional for full production parity:
  - Docker Desktop (for PostgreSQL/Redis via `infrastructure/docker-compose.yml`, Semgrep container scans, and **Proof Mode** `--network=none` sandbox execution)
  - `GROQ_API_KEY` in `.env` (or local Ollama on `http://localhost:11434`) for LLM natural-language synthesis

## 2. Start PostgreSQL, Backend & Web UI

```powershell
# Optional: Start PostgreSQL via Docker Compose (set POSTGRES_PORT=5433 in .env if 5432 is busy)
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d --wait postgres
cd backend; .\.venv\Scripts\alembic.exe upgrade head; cd ..

# Terminal 1 — FastAPI Backend
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — React Web App
cd apps/web
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://localhost:5173` in your browser.

## 3. Guided Walkthrough

1. **Sign Up / Sign In:** Create a local account on `/register` (passwords hashed with bcrypt; JWT session stored client-side).
2. **Connect & Index a Repository:** On the Dashboard, connect `https://github.com/rnithish18/REPOSYN.git` (`main`) or click **Connect Sample Repo** for offline evaluation, then click **Index Files**.
3. **Explore Code, Dependency Graph & Blast Radius:** Open `/explorer` to browse files in Monaco Editor, inspect extracted Python AST / Tree-sitter symbols, switch to **Dependency Graph**, or open **Blast Radius** to trace direct/transitive dependents and function call sites.
4. **Run the Five AI Agents:** Trigger an analysis job from Dashboard or `/agents` and watch `repository_intelligence`, `bug_hunter`, `security_guardian`, `test_architect`, and `code_review` execute with real status telemetry.
5. **Inspect Evidence Trail, Proof Mode & Fix Preview:** Open `/bugs` and `/security`. Each finding displays its **Evidence Trail** verification status (`verified` / `partial_line_mismatch` / `missing_file`), commit SHA, and redacted source excerpt. Click **Prove in Sandbox** on a bug finding to generate a reproducing test (executed strictly inside a `--network=none` container when Docker is available), or **Generate Fix Preview** to generate a unified diff verified in the Docker sandbox with a read-only **Copy patch** button.
6. **Dependency Audit, Health Score, Scan Comparison & PR Review:** On `/security`, click **Run Dependency Audit** to run `pip-audit` / `npm audit` in the Docker sandbox. On `/analytics`, inspect the **Repository Health Score**, formula breakdown, scan trend chart, and **Scan Comparison** diff. On `/review`, paste a public GitHub PR URL under **Pull Request Review (Read-Only)** to analyze only changed files and diff hunks.
7. **Ask the Grounded Repository Chatbot:** Open `/chat` and ask questions such as `"Where is authentication implemented?"` or `"Which function handles database connections?"` — every answer cites exact file paths and line ranges from ChromaDB + AST metadata.
8. **VS Code Extension:** Open `apps/vscode-extension` in VS Code and press `F5` (or run `code --extensionDevelopmentPath=apps/vscode-extension`) to test `REPOSYN: Analyze Current File`, `Explain Selected Code`, `Find Potential Bugs`, `Generate Unit Tests`, `Review Current File`, and `Analyze Workspace`.
9. **v2.0 Architecture, Attack Simulator & Collaboration Hub:** On `/explorer`, open **AI Architecture** to inspect grounded layers and export SVG/PNG. On `/security`, run **Security Attack Simulator** (bundled sample apps inside `--network=none` Docker). On `/collaboration`, create a workspace, assign findings, post triage comments, and inspect RBAC activity history.
