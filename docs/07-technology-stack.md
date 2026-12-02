# 7. Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Web UI | React + TypeScript + Vite | Dashboard and repository workspace |
| Styling | Tailwind CSS | Consistent responsive UI |
| Routing | React Router | Page navigation |
| API client | Axios | Backend communication |
| State | Zustand / TanStack Query | UI state and server cache |
| Charts | Recharts | Analytics |
| Code editor | Monaco Editor | Source display |
| Graph UI | @xyflow/react | Dependency visualization |
| Backend | Python + FastAPI | REST API |
| Validation | Pydantic | Request/response schemas |
| ORM | SQLAlchemy | Relational persistence |
| Migrations | Alembic | Database schema changes |
| GitHub | PyGithub or GitHub REST API via httpx | Repository access |
| Parsing | Python AST + Tree-sitter | Code structure |
| Orchestration | LangGraph + LangChain Core | Agent workflows |
| LLM | Groq API | Hosted inference option |
| Local inference | Ollama | Local alternative |
| Embeddings | Sentence Transformers | Vector embeddings |
| Vector DB | ChromaDB | Semantic retrieval |
| Relational DB | PostgreSQL | Users, jobs, metadata and findings |
| Cache/queue | Redis | Optional jobs/cache |
| Graph | NetworkX | Dependency graph analysis |
| Python lint | Ruff | Lint and formatting checks |
| Python security | Bandit | Python security patterns |
| Multi-language rules | Semgrep | Static pattern analysis |
| Secret scanning | detect-secrets | Secret-like strings |
| Tests | pytest, pytest-asyncio | Backend testing |
| Extension | VS Code Extension API + TypeScript | Editor integration |
| Containers | Docker Compose | Local service orchestration |

## Free/open-source-first policy
Use open-source local tools wherever practical. Groq and other hosted services may provide free tiers, but their quotas, supported models and policies can change. Keep model configuration replaceable and provide Ollama as a local fallback. Do not promise unlimited free inference.
