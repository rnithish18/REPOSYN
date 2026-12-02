# Changelog

All notable changes to REPOSYN are documented in this file.

## [Unreleased]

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
