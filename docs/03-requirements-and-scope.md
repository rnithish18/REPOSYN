# 3. Requirements and Scope

## 3.1 Functional requirements
1. User registration and login.
2. Connect a GitHub repository and select a branch.
3. List connected repositories and their indexing status.
4. Filter files by extension, size, generated/vendor status and ignore rules.
5. Parse Python and JavaScript files.
6. Extract functions, classes, imports and source locations.
7. Build file-level dependency relationships.
8. Chunk code and create embeddings.
9. Retrieve relevant chunks for repository questions.
10. Run the five agents through an orchestrator.
11. Run static analysis and security scanners.
12. Store jobs, agent runs and findings.
13. Generate tests and code-review suggestions.
14. Display reports and analytics.
15. Expose selected functionality inside VS Code.

## 3.2 Non-functional requirements
- Security: protect tokens, enforce ownership and treat repository text as untrusted.
- Reliability: jobs have explicit queued/running/completed/failed states.
- Explainability: findings include evidence, location and confidence/verification status.
- Performance: use background processing for large repositories.
- Maintainability: separate API, ingestion, parsing, indexing, agents and UI.
- Portability: local development with optional Docker services.
- Accessibility: readable contrast, keyboard navigation and clear status labels.
- Cost control: free/open-source-first and configurable model provider.

## 3.3 In scope for the first complete version
- Python and JavaScript analysis.
- GitHub public repository ingestion; private repositories only after secure OAuth/token flow is implemented.
- React web dashboard.
- FastAPI backend.
- Five agent workflows.
- ChromaDB retrieval and PostgreSQL metadata.
- Static-analysis integration.
- VS Code extension commands.

## 3.4 Out of scope for the initial version
- Guaranteed detection of every defect.
- Automatic production code changes or automatic commits.
- Arbitrary execution of repository programs on the API server.
- Full support for every programming language.
- Enterprise-scale multi-tenant compliance certification.
- Guaranteed free unlimited hosted AI inference.

## 3.5 User roles
Prototype can begin with a single authenticated user role. A later version may add owner, collaborator, reviewer and administrator roles with repository-level permissions.
