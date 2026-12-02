# 2. Problem Statement and Objectives

## 2.1 Problem statement
Modern repositories can contain many files, modules, dependencies and coding conventions. Understanding them manually takes time. Developers may miss logical defects, unsafe patterns, missing edge cases and maintainability issues. Generic AI assistants can provide answers that are not grounded in the actual repository and may invent file details or findings.

## 2.2 Proposed solution
REPOSYN combines repository ingestion, language parsing, static analysis, vector retrieval and five specialized agent workflows. It returns structured findings with evidence, severity, affected file/line and suggested next steps.

## 2.3 Main objectives
- Connect GitHub repositories securely.
- Index Python and JavaScript source code.
- Extract files, functions, classes, imports and relationships.
- Build a navigable dependency graph.
- Answer questions using repository-grounded retrieval.
- Identify potential bugs and security concerns.
- Generate unit-test suggestions and edge cases.
- Review code quality, duplication and performance opportunities.
- Provide a web dashboard and VS Code commands.
- Evaluate precision, false positives, evidence accuracy and processing time.

## 2.4 Measurable targets for the prototype
- Successfully index a selected sample repository within configured limits.
- Show file/function/class metadata with correct source locations.
- Return citations to retrieved files/chunks for repository Q&A.
- Associate scanner findings with their original file and line when available.
- Validate all agent responses against structured schemas.
- Generate tests that pass syntax checks; execution must be isolated and optional.
- Record job state and failures rather than silently dropping tasks.

These are evaluation targets, not claims of guaranteed accuracy or 100% bug detection.
