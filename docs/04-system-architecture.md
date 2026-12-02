# 4. System Architecture

## 4.1 High-level architecture
```text
React Web Dashboard                 VS Code Extension
        |                                   |
        +--------------- HTTPS/API --------+
                            |
                       FastAPI
                            |
             Authentication + Authorization
                            |
                   Repository Service
                            |
                  GitHub / Workspace Input
                            |
               File Filtering and Ingestion
                            |
                Python / JavaScript Parsing
                            |
            +---------------+----------------+
            |               |                |
       PostgreSQL       ChromaDB        Dependency Graph
      metadata/jobs     embeddings        (NetworkX)
            |               |                |
            +---------------+----------------+
                            |
                   LangGraph Orchestrator
                            |
       +--------------------+----------------------+
       |           |          |          |          |
   Repository   Bug Hunter  Security   Test      Code Review
   Intelligence              Guardian  Architect  Agent
       |           |          |          |          |
       +--------------------+----------------------+
                            |
                  Result Validation/Aggregation
                            |
                Findings, Reports, Chat History
                            |
                   Web UI / VS Code UI
```

## 4.2 Processing workflow
1. User connects a repository and selects a branch.
2. Backend validates the URL and authorization.
3. Repository loader fetches permitted files.
4. File filter excludes secrets, binaries, generated folders and oversized files according to policy.
5. Parsers extract syntax-level metadata and source locations.
6. Chunker creates retrieval-sized code segments.
7. Embedding service converts chunks into vectors.
8. ChromaDB stores vectors and metadata; PostgreSQL stores relational records.
9. NetworkX builds file/module dependency relationships.
10. Static tools run in a controlled environment.
11. LangGraph orchestrates relevant agent workflows.
12. Output schemas are validated and findings are deduplicated.
13. Job status and results are stored.
14. UI displays progress, evidence, recommendations and verification state.

## 4.3 Design choices
- FastAPI: Python API and async-friendly services.
- LangGraph: explicit stateful orchestration and conditional workflows.
- Tree-sitter: syntax-aware parsing for multiple languages.
- Python AST: reliable Python-specific extraction.
- ChromaDB: local vector retrieval during prototype development.
- PostgreSQL: relational source of truth for users, repositories, jobs and findings.
- NetworkX: in-memory dependency graph; persist edges in PostgreSQL.
- Redis: optional cache/queue support as processing grows.

## 4.4 Deployment shape
Development can run locally with the frontend, backend, PostgreSQL and Redis in separate processes/containers. ChromaDB can run embedded/local for the prototype. Production deployment should separate API and worker processes, configure persistent storage, TLS, secrets and resource limits.
