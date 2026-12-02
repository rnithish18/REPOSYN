# 18. Risks, Limitations and Future Scope

## 18.1 Risks and mitigations
| Risk | Mitigation |
|---|---|
| LLM hallucinations | Require evidence, structured output and verification status |
| False-positive findings | Combine scanners with contextual review and human confirmation |
| GitHub rate limits | Cache metadata, backoff and show rate-limit status |
| Large repositories | File/size limits, background jobs and incremental indexing |
| Prompt injection in source | Treat repository content as untrusted data and restrict tools |
| Secret leakage | Redaction, least privilege and safe logging |
| Hosted model downtime | Provider abstraction and local Ollama fallback |
| Dependency incompatibility | Pin/test versions and maintain lock files |
| Unsafe test execution | Do not execute by default; sandbox with strict controls if enabled |
| Cost/free-tier changes | Configurable provider and usage limits |

## 18.2 Known limitations
- Initial parsing targets Python and JavaScript; other languages require parsers and tests.
- Static analysis cannot prove the absence of bugs.
- AI-generated explanations and tests require developer review.
- Dependency relationships inferred from imports may not represent all runtime behavior.
- Hosted free-tier access is subject to provider limits and policy changes.
- Private repository access requires secure GitHub authorization and careful token handling.

## 18.3 Future enhancements
- TypeScript, Java, C/C++, Go and additional languages.
- Pull-request review integration.
- Incremental analysis after commits.
- SARIF import/export.
- CI/CD pipeline integration.
- Team workspaces and reviewer collaboration.
- Custom rule packs and organization policies.
- More advanced call graphs and data-flow analysis.
- Historical quality trends.
- Optional human-approved patch generation.
- Self-hosted deployment and enterprise controls.
