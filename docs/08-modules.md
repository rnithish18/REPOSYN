# 8. Modules and Implementation Details

## 8.1 Authentication module
- Register/login, password hashing, token issuance and refresh/revocation strategy.
- Associate all repositories and jobs with the authenticated user.
- Never store plaintext passwords or log access tokens.

## 8.2 GitHub integration module
- Validate host and repository URL.
- Resolve owner/repository/branch.
- Fetch repository tree and file contents using least-privilege access.
- Public repositories can be the first milestone; private repositories require a secure authorization flow.
- Handle rate limits, missing branches, deleted repositories and permission errors.

## 8.3 File filtering module
- Respect `.gitignore` and configurable ignore rules.
- Exclude `.git`, `node_modules`, virtual environments, build output, caches, binaries and generated files by default.
- Exclude or redact `.env`, private keys, credentials and secret-bearing files.
- Apply maximum file size, file count and total repository size limits.

## 8.4 Parsing module
- Python AST extracts modules, classes, functions, imports and source lines.
- Tree-sitter parses JavaScript and can later support TypeScript.
- Handle syntax errors gracefully and record parser warnings.
- Store source offsets/line ranges to support accurate evidence.

## 8.5 Dependency module
- Build directed file/module relationships from imports.
- Use NetworkX for traversal, cycle detection and visualization data.
- Distinguish direct imports from inferred runtime dependencies.
- Persist edges for repeatable UI queries.

## 8.6 Indexing/RAG module
- Chunk code by semantic boundaries (function/class/module) rather than arbitrary character windows wherever possible.
- Attach metadata: repository, branch, path, language, symbol, start/end lines and content hash.
- Embed chunks and upsert into ChromaDB.
- Retrieve top relevant chunks and apply metadata filters.
- Include file/line references in answers; state when evidence is insufficient.

## 8.7 Static analysis module
- Run Ruff, Bandit, Semgrep and detect-secrets as configured.
- Normalize scanner output to a shared finding schema.
- Capture tool version, rule ID, severity, path and line.
- Do not treat every warning as a confirmed exploitable vulnerability.

## 8.8 Agent module
- Each agent has a narrow prompt, typed input and structured output.
- Orchestrator controls order, parallelism, retries and timeouts.
- Use deterministic tool evidence wherever possible.
- Validate and deduplicate results before storage.

## 8.9 Reporting module
- Generate repository summary, scan metadata, findings, severity distribution, recommendations and limitations.
- Include timestamps, branch/commit hash and scanner/model versions.
- Provide JSON initially; PDF/HTML export can be added later.

## 8.10 VS Code extension module
- Register commands and read active editor/selection/workspace files.
- Send minimal required context to the backend over authenticated HTTPS.
- Show results using Webview/TreeView/Diagnostics as appropriate.
- Do not upload a whole workspace without explicit user action and clear consent.
