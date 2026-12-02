# 13. Setup and Installation Guide

## 13.1 Prerequisites
- Python 3.12 recommended.
- Node.js LTS and npm.
- Git.
- VS Code.
- Docker Desktop optional for PostgreSQL/Redis.
- GitHub account.
- Groq API key if using hosted inference; Ollama if using local inference.

Check versions:
```bash
python --version
node --version
npm --version
git --version
```

## 13.2 Create the project
```bash
mkdir reposyn
cd reposyn
mkdir backend
```

## 13.3 Backend virtual environment
Windows:
```powershell
cd backend
python -m venv venv
venv\\Scripts\\activate
```
macOS/Linux:
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
```

## 13.4 Install backend dependencies
```bash
pip install fastapi "uvicorn[standard]" pydantic-settings
pip install sqlalchemy "psycopg[binary]" alembic
pip install httpx PyGithub
pip install langgraph langchain-core groq
pip install sentence-transformers chromadb
pip install tree-sitter tree-sitter-python tree-sitter-javascript
pip install networkx
pip install ruff bandit semgrep detect-secrets
pip install pytest pytest-asyncio
pip freeze > requirements.txt
```
`pip freeze` records the current environment. Review compatibility and use a reproducible lock/constraints strategy before sharing or deploying.

## 13.5 Create React frontend
From project root:
```bash
npm create vite@latest apps/web -- --template react-ts
cd apps/web
npm install
npm install react-router-dom axios lucide-react
npm install framer-motion @xyflow/react recharts
npm install @monaco-editor/react zustand
npm install @tanstack/react-query zod
npm install -D tailwindcss @tailwindcss/vite
npm run dev
```

## 13.6 Create VS Code extension
```bash
npm install -g yo generator-code
yo code
```
Choose a new TypeScript extension. Use `reposyn` as the project/extension identifier. Follow the generated project's instructions to run the Extension Development Host.

## 13.7 Environment variables
Create `.env` locally based on `.env.example`:
```env
GROQ_API_KEY=
GROQ_MODEL=
DATABASE_URL=postgresql+psycopg://reposyn:localpassword@localhost:5432/reposyn
APP_ENV=development
SECRET_KEY=replace_with_a_random_secret
FRONTEND_URL=http://localhost:5173
GITHUB_TOKEN=
```
Never commit `.env`. Use a strong random secret. Do not put server-side API keys in frontend variables.

## 13.8 Optional Docker services
A local compose file can run PostgreSQL 16 and Redis 7. Use persistent volumes and local-only credentials. Start:
```bash
docker compose -f infrastructure/docker-compose.yml up -d
```
Do not expose development databases publicly.

## 13.9 Run backend
From `backend/` with the virtual environment active:
```bash
uvicorn app.main:app --reload --port 8000
```
Open:
- `http://localhost:8000`
- `http://localhost:8000/docs`
- `http://localhost:8000/api/v1/health`

## 13.10 Run frontend
From `apps/web/`:
```bash
npm install
npm run dev
```
Vite typically serves at `http://localhost:5173`.
