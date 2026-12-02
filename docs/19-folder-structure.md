# 19. Recommended Source Folder Structure

```text
reposyn/
├── README.md
├── .env.example
├── .gitignore
├── assets/
│   └── reposyn-project-cover.png
├── apps/
│   ├── web/
│   │   └── src/
│   │       ├── components/
│   │       ├── pages/
│   │       ├── hooks/
│   │       ├── services/
│   │       ├── store/
│   │       ├── types/
│   │       └── App.tsx
│   └── vscode-extension/
│       ├── src/
│       │   ├── extension.ts
│       │   ├── api.ts
│       │   ├── commands/
│       │   ├── providers/
│       │   └── panels/
│       ├── package.json
│       └── tsconfig.json
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── database/
│   │   ├── ingestion/
│   │   │   ├── github.py
│   │   │   ├── file_filter.py
│   │   │   └── repository_loader.py
│   │   ├── parsing/
│   │   │   ├── python_parser.py
│   │   │   ├── javascript_parser.py
│   │   │   └── dependency_graph.py
│   │   ├── indexing/
│   │   │   ├── chunker.py
│   │   │   ├── embeddings.py
│   │   │   └── vector_store.py
│   │   ├── agents/
│   │   │   ├── orchestrator.py
│   │   │   ├── state.py
│   │   │   ├── repository_agent.py
│   │   │   ├── bug_agent.py
│   │   │   ├── security_agent.py
│   │   │   ├── test_agent.py
│   │   │   └── review_agent.py
│   │   ├── analysis/
│   │   │   ├── static_analysis.py
│   │   │   └── findings.py
│   │   ├── services/
│   │   │   ├── llm_provider.py
│   │   │   └── report_service.py
│   │   └── main.py
│   ├── tests/
│   └── requirements.txt
├── infrastructure/
│   ├── docker-compose.yml
│   └── Dockerfile
├── docs/
└── tests/
```

This is the target architecture. Empty source folders in this documentation pack are placeholders; implementation is completed incrementally following the roadmap.
