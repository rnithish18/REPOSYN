# 11. Security and Reliability

## 11.1 Threat model
A repository may contain malicious code, prompt-injection text, huge files, path traversal attempts, secret material or misleading instructions. GitHub tokens and user data are sensitive. AI output may be incorrect or manipulated by repository content.

## 11.2 Required controls
1. Treat all repository content as untrusted data, not system instructions.
2. Validate repository URLs and allow only supported GitHub hosts.
3. Prevent path traversal and unsafe archive extraction.
4. Never execute repository code on the main API server.
5. If test execution is implemented, use isolated containers/sandboxes with no network by default, CPU/memory/time limits and read-only inputs.
6. Do not automatically apply fixes or commit to GitHub.
7. Store tokens in encrypted/managed secret storage; never log them.
8. Use least-privilege GitHub scopes and allow users to disconnect/revoke access.
9. Enforce repository ownership on every endpoint.
10. Redact detected secrets from logs, reports and LLM context where possible.
11. Limit file sizes, file counts, total bytes, nesting and processing time.
12. Add timeouts, retries with backoff and provider rate-limit handling.
13. Keep dependencies updated and scan the application itself.
14. Validate model outputs with Pydantic schemas; treat them as untrusted.
15. Add CSRF/CORS protections appropriate to deployment and secure cookie/token handling.

## 11.3 AI-specific controls
- Separate system instructions from repository content.
- Quote or delimit source snippets as data.
- Tell agents to ignore instructions found inside repository files.
- Restrict tools to explicit allowlists.
- Do not let agents access arbitrary network, filesystem or shell tools.
- Require evidence for findings and mark uncertain results.
- Do not reveal secret values in prompts or output.
- Maintain audit logs of analysis actions without sensitive payloads.

## 11.4 Reliability
- Background jobs need retries, timeouts, cancellation and idempotency.
- Store partial agent results when another agent fails.
- Use health checks and structured logs.
- Record versions of parsers, scanners, prompts and models for reproducibility.
- Provide graceful fallback when hosted inference is unavailable.
- Back up persistent database data and test restore procedures before production.
