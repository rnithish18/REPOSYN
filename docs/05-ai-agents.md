# 5. Five AI Agents

The five agents are specialized logical workflows coordinated by one LangGraph orchestrator. They may share one LLM provider/model. Each agent receives only the repository context and tools needed for its task.

## 5.1 Repository Intelligence Agent
**Purpose:** Build an understandable picture of the codebase.
- Summarize repository purpose and major components.
- Explain folders, modules, classes and functions.
- Trace likely execution paths using parser and dependency data.
- Identify important entry points and external dependencies.
- Answer natural-language questions with retrieved file evidence.
**Inputs:** repository metadata, parsed symbols, dependency graph, retrieved chunks.
**Outputs:** architecture summary, component map, explanations and source references.

## 5.2 Bug Hunter Agent
**Purpose:** Investigate suspicious code and potential logical defects.
- Review scanner warnings and relevant code paths.
- Look for boundary-condition, null/None, exception-handling and state-management risks.
- Explain a reproducible scenario where possible.
- Suggest a minimal correction without applying it automatically.
**Inputs:** parser metadata, static-analysis findings, relevant chunks and tests.
**Outputs:** issue description, severity, evidence, location, reproduction idea and suggested fix.
**Rule:** Never invent a line number; use `unknown` when the source location is unavailable.

## 5.3 Security Guardian Agent
**Purpose:** Identify potentially unsafe coding patterns.
- Review hardcoded-secret scan results.
- Review unsafe input handling and injection-prone patterns.
- Review insecure deserialization, weak cryptographic usage and risky subprocess patterns where relevant.
- Review dependency vulnerability scan output.
- Explain impact and mitigation.
**Inputs:** Bandit/Semgrep/detect-secrets and dependency scanner output, code context.
**Outputs:** security finding, evidence, affected location, severity and remediation.
**Rule:** Do not expose secret values in reports; redact them.

## 5.4 Test Architect Agent
**Purpose:** Improve test coverage.
- Identify public functions and important branches.
- Suggest normal, boundary, invalid-input and failure-path tests.
- Generate pytest tests for Python and an appropriate JavaScript test style.
- Explain mocks/fixtures needed.
- Check generated test syntax and schema.
**Inputs:** function signatures, code chunks, existing tests and bug findings.
**Outputs:** test plan, test code, edge-case list and expected behavior.
**Rule:** Generated tests are suggestions; validate and run only in a sandbox.

## 5.5 Code Review Agent
**Purpose:** Improve maintainability and quality.
- Detect duplication and overly complex functions.
- Review naming, modularity, readability and documentation.
- Identify possible performance bottlenecks.
- Recommend refactoring in small steps.
- Distinguish style suggestions from correctness/security issues.
**Inputs:** parsed structure, lint output, code context and repository conventions.
**Outputs:** review summary, prioritized recommendations and evidence.

## 5.6 Orchestration
Suggested graph:
```text
START -> LoadJobContext -> RunStaticScans
      -> RepositoryAgent
      -> [BugHunter, SecurityGuardian, TestArchitect, CodeReview]
      -> ValidateSchemas -> Deduplicate -> PersistResults -> END
```
Agents may run in parallel when their inputs are ready. The graph should support retry limits, timeouts, cancellation and partial failure. A failed agent should not erase successful results from other agents.

## 5.7 Shared structured finding schema
```json
{
  "agent": "bug_hunter",
  "category": "bug",
  "title": "Potential boundary-condition issue",
  "severity": "medium",
  "file_path": "src/example.py",
  "line_start": 18,
  "line_end": 24,
  "evidence": "Short quoted or summarized source evidence",
  "explanation": "Why this may be a problem",
  "recommendation": "Suggested next step",
  "confidence": 0.72,
  "verification_status": "needs_review"
}
```
The confidence field is an internal estimate, not a probability guarantee. Validate values and required fields before persistence.
