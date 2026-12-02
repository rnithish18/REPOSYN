# 15. Eight-Week Development Roadmap

| Week | Focus | Main tasks | Expected output |
|---|---|---|---|
| 1 | Foundation | Repo setup, React shell, FastAPI, health check, extension skeleton | Working clients and API |
| 2 | GitHub integration | Auth design, connect repo, branches, tree fetch, file filters | Repository ingestion |
| 3 | Code intelligence | Python AST, Tree-sitter JS, symbols, imports, dependency graph | Parsed repository map |
| 4 | RAG | Chunking, embeddings, ChromaDB, retrieval and grounded chat | Repository Q&A |
| 5 | Five agents | LangGraph state, orchestrator, five agent workflows and schemas | Multi-agent analysis |
| 6 | Static analysis | Ruff, Bandit, Semgrep, secret scan, test suggestions, code review | Evidence-backed findings |
| 7 | Interfaces | Dashboard, agent workspace, reports, graph, extension commands | Integrated product |
| 8 | Quality and delivery | Testing, fixes, docs, deployment, evaluation and demo | Final project submission |

## Milestone gates
- End of week 1: clients communicate.
- End of week 2: repository files are fetched safely.
- End of week 3: parser output and dependency graph are inspectable.
- End of week 4: chat answers cite repository context.
- End of week 5: all five agents return schema-valid results.
- End of week 6: scanners produce normalized findings.
- End of week 7: web and extension workflows are connected.
- End of week 8: reproducible demo and evaluation report are ready.

## Priority advice
Build a narrow vertical slice first: connect one small public repository, parse Python files, run Ruff/Bandit, display findings, then add retrieval and agents. Avoid trying to complete every feature simultaneously.
