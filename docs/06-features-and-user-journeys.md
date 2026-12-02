# 6. Features and User Journeys

## 6.1 Core feature catalogue
- Authentication and user-specific repository access.
- GitHub repository connection and branch selection.
- Repository explorer with file tree and source viewer.
- Python/JavaScript parsing and symbol extraction.
- Dependency graph visualization.
- Semantic code search and repository-grounded chatbot.
- Five-agent analysis workspace.
- Bug and security findings with severity and locations.
- AI test generation and edge-case suggestions.
- Code quality review and refactoring suggestions.
- Job progress, run history and reports.
- Developer analytics such as finding counts and scan duration.
- VS Code commands for active file, selection and workspace.

## 6.2 Main web pages
1. **Landing page:** logo, value proposition, features, GitHub connect CTA and documentation.
2. **Dashboard:** repository count, indexed files, recent jobs, open findings, security alerts and activity.
3. **Repository explorer:** file tree, code viewer, symbol search and dependency graph.
4. **Agent workspace:** five agent cards, status, progress, input context and results.
5. **Findings:** filter by category/severity/status; show evidence, file and line.
6. **Test generation:** suggested tests, copy/export, validation status.
7. **Code review:** prioritized maintainability and performance recommendations.
8. **Analytics:** scan history, finding trends and processing time.
9. **Settings:** provider configuration, account and GitHub connection management.

## 6.3 User journey: connect and analyze
1. Sign in.
2. Connect GitHub.
3. Choose repository and branch.
4. Review file inclusion/exclusion summary.
5. Start indexing.
6. Start analysis.
7. Watch job and agent progress.
8. Open findings and inspect evidence.
9. Review suggested tests and fixes.
10. Export/share report.

## 6.4 User journey: VS Code
1. Install the REPOSYN extension.
2. Open a Python or JavaScript workspace.
3. Configure the backend URL and authentication.
4. Run `REPOSYN: Analyze Current File` or `REPOSYN: Analyze Workspace`.
5. View results in a VS Code panel/diagnostics list.
6. Open the affected source location and inspect the suggestion.
7. Apply changes manually and rerun analysis.

## 6.5 VS Code command list
- REPOSYN: Analyze Current File
- REPOSYN: Explain Selected Code
- REPOSYN: Find Potential Bugs
- REPOSYN: Generate Unit Tests
- REPOSYN: Review Current File
- REPOSYN: Analyze Workspace
