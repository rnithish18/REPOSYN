# 16. Testing and Evaluation

## 16.1 Unit tests
- URL validation and file filtering.
- Python AST extraction.
- JavaScript Tree-sitter extraction.
- Chunking and metadata.
- Embedding/vector-store adapters.
- Dependency graph creation and cycle detection.
- Agent input/output schemas.
- Finding normalization and deduplication.
- API validation and authorization.

## 16.2 Integration tests
- GitHub API and rate-limit behavior.
- PostgreSQL repositories/jobs/findings.
- ChromaDB indexing and retrieval.
- Scanner output parsing.
- LangGraph orchestration and partial failures.
- React-to-FastAPI requests.
- VS Code extension-to-backend communication.

## 16.3 System tests
- Connect and analyze a known sample repository.
- Verify file and line references.
- Confirm secret values are redacted.
- Check findings filters and report export.
- Check large repository limits and cancellation.
- Check provider outage and fallback behavior.
- Confirm unauthorized users cannot read another user's repository.

## 16.4 Evaluation metrics
| Metric | Meaning |
|---|---|
| Precision | Share of reported findings that are valid |
| Recall | Share of known issues found |
| False-positive rate | Share of incorrect findings |
| Location accuracy | Whether file/line references point to relevant code |
| Test validity | Whether generated tests parse and behave as expected |
| Retrieval relevance | Whether retrieved chunks answer the question |
| Processing time | Time from job start to completion |
| Failure rate | Share of jobs/agents that fail |

Use a labeled sample repository and manually verified findings. Report the dataset and evaluation method. Do not claim 100% bug/security detection.
