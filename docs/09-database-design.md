# 9. Database Design

PostgreSQL is the relational source of truth. ChromaDB stores vector embeddings and metadata references. Avoid duplicating the full source of truth in the vector database.

## 9.1 Main tables
| Table | Important fields | Purpose |
|---|---|---|
| users | id, name, email, password_hash, created_at | User accounts |
| repositories | id, user_id, repo_url, name, owner, branch, commit_sha, created_at | Connected repositories |
| files | id, repo_id, file_path, language, content_hash, size_bytes, indexed_at | Indexed file metadata |
| code_chunks | id, file_id, chunk_text, embedding_id, symbol_name, line_start, line_end | Retrieval chunk references |
| dependencies | id, repo_id, source_file, target_file, relation | File/module relationships |
| analysis_jobs | id, repo_id, status, started_at, completed_at, error_message | Analysis job lifecycle |
| findings | id, job_id, agent_run_id, type, severity, title, description, file_path, line_start, line_end, evidence, status | Findings |
| agent_runs | id, job_id, agent_name, status, result_json, started_at, completed_at | Agent execution history |
| test_suggestions | id, finding_id, test_code, language, validation_status | Generated test suggestions |
| chat_history | id, repo_id, user_id, role, message, created_at | Repository chat history |

## 9.2 Relationship summary
- One user has many repositories.
- One repository has many files and analysis jobs.
- One file has many code chunks.
- One repository has many dependency edges.
- One analysis job has many agent runs and findings.
- One finding may have many test suggestions.
- One repository has many chat messages.

## 9.3 Recommended constraints and indexes
- Unique user email.
- Foreign keys with deliberate deletion policy.
- Unique repository identity per user (owner/name/branch as appropriate).
- Index `repositories.user_id`, `files.repo_id`, `analysis_jobs.repo_id`, `findings.job_id`, `findings.severity`, `findings.file_path`.
- Add created/updated timestamps and audit metadata.
- Use UUID primary keys or another consistent identifier strategy.
- Store embeddings outside PostgreSQL initially; retain stable embedding IDs and metadata references.

## 9.4 Job statuses
`queued`, `running`, `completed`, `completed_with_warnings`, `failed`, `cancelled`.

## 9.5 Finding statuses
`new`, `needs_review`, `confirmed`, `false_positive`, `resolved`, `accepted_risk`.
