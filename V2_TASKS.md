# REPOSYN v2.0 Upgrade Tracker

**Branch:** `v2`  
**Repository:** `https://github.com/rnithish18/REPOSYN.git`  
**Started:** 2026-12-19

| Stage | Feature | Backend | Frontend | Tests | Status | Evidence / Notes |
|---|---|---|---|---|---|---|
| 1 | AI Auto-Fix Studio (Detect, Prove, Fix, Verify) | PASS | PASS | PASS | PASS | Extended `fix_preview.py`, `FixPreviewResponse` (`before_code`, `after_code`), and `FindingCard.tsx` with Before/After Code view, Unified Diff, Copy patch, and Download `.patch` buttons. Verified `ruff check .` (0 errors), `test_fix_preview.py` (`4 passed`), `apps/web` `npm run build`, and live Groq (`qwen/qwen3.8-27b`) + Docker `python:3.12-slim` sandbox (`Verified`, `PASSED 1 test(s)`, `has_before=True`, `has_after=True`). |
| 2 | Smart Pull Request Intelligence | PASS | PASS | PASS | PASS | Extended `pr_review.py`, `PullRequestReviewResponse` (`review_summary`), and `ReviewPage.tsx` with structured PR review summary, risk level, hunk counts, and findings by file/line (read-only). Verified `ruff check .` (0 errors), `test_pr_review.py` (`4 passed`), `apps/web` `npm run build`, and live read-only review of `https://github.com/pallets/flask/pull/6176` (`20` findings, `risk_level='medium'`). |
| 3 | Repository Health Intelligence & Evolution Timeline | PASS | PASS | PASS | PASS | Added `fetch_commit_timeline` (`github.py`), `compute_evolution_timeline` (`health_and_compare.py`), `GET /api/v1/repositories/{repo_id}/evolution`, and Evolution Timeline & Hotspots UI in `AnalyticsPage.tsx`. Verified `ruff check .` (0 errors), `test_health_and_compare.py` (`1 passed`), `apps/web` `npm run build`, and live GitHub + DB run on `rnithish18/REPOSYN` (`15` commits, `most_changed` + `recurring` files). |
| 4 | AI Architecture Generator | PASS | PASS | PASS | PASS | Added `backend/app/services/architecture_diagram.py`, `GET /api/v1/repositories/{repo_id}/architecture-diagram`, and `ArchitectureDiagramView.tsx` (`@xyflow/react`, uncertain edges marked dashed amber, SVG & PNG export) inside `ExplorerPage.tsx`. Verified `ruff check .` (0 errors), `test_architecture_diagram.py` (`1 passed`), `apps/web` `npm run build`, and live run on `rnithish18/REPOSYN` (`frontend` 33, `backend` 55, `database` 7, `services` 23; `frontend->backend` `uncertain=True`). |
| 5 | Upgrades to Existing Features (Code Graph, RepoMind, Test Generator Pro) | PENDING | PENDING | PENDING | PENDING | Graph search/cycle/high-risk/click-to-code; RepoMind docs generator + explain-function; Test Generator Pro coverage-gap, regression test, and Docker sandbox runner. |
| 6 | Security Attack Simulator | PENDING | PENDING | PENDING | PENDING | Bundled vulnerable sample apps (SQLi, XSS, weak auth) tested strictly inside isolated `--network=none` Docker sandbox. |
| 7 | Collaboration Hub | PENDING | PENDING | PENDING | PENDING | Workspaces with roles (`owner`, `maintainer`, `reviewer`, `viewer`), assignable findings, comments, status & activity history + RBAC tests. |
