# Changelog

All notable changes to REPOSYN are documented in this file.

## [Unreleased]

### Phase 1 — Project Foundation (Completed)
- Inspected starter specification (`docs/01`–`docs/20`), brand assets (`assets/`), and starter code.
- Created `IMPLEMENTATION_PLAN.md`, `ARCHITECTURE_DECISIONS.md`, `DEVELOPMENT_STATUS.md`, and `CHANGELOG.md`; updated `README.md` with relative asset/doc links and setup instructions.
- Added `infrastructure/docker-compose.yml` and `infrastructure/Dockerfile`.
- Implemented backend core config, bcrypt/JWT/Fernet security, secret redaction filter, all 10 SQLAlchemy ORM models, Alembic migration `0001_initial_schema`, `/api/v1/health`, and `/api/v1/auth/*` endpoints.
- Built React + TypeScript + Vite + Tailwind CSS v4 web foundation (`apps/web`) with REPOSYN branding, Landing page, Auth pages, Demo fixture preview, Protected Dashboard, and Provider Settings.
- Built VS Code extension skeleton (`apps/vscode-extension`) with `Analyze Current File` and `Check Backend Connection` commands plus tests.
- Verified with `pytest` (`4/4`), `vitest` (`3/3`), `tsc -b && vite build`, `alembic upgrade head`, and extension `npm test` (`2/2`).
