# 14. First Coding Milestone

## Goal
Prove that the React frontend can communicate with the FastAPI backend. Do not start with all five agents, vector databases and GitHub ingestion at once.

## 14.1 Backend starter
Create `backend/app/main.py`:
```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="REPOSYN API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {"message": "Welcome to REPOSYN"}

@app.get("/api/v1/health")
def health():
    return {"status": "online", "project": "REPOSYN"}
```

Run from `backend/`:
```bash
uvicorn app.main:app --reload --port 8000
```

## 14.2 Frontend API client
Create `apps/web/src/services/api.ts`:
```typescript
import axios from "axios";

const api = axios.create({
  baseURL: "http://localhost:8000/api/v1",
});

export const checkBackend = async () => {
  const response = await api.get("/health");
  return response.data;
};

export default api;
```

Display the returned backend status on the first dashboard screen. Add loading and error states.

## 14.3 VS Code extension first command
Create a command that reads the active editor's file name and displays it in an information message. This verifies that the extension launches and can access the active editor. Connect it to FastAPI in a later milestone.

## 14.4 Acceptance checklist
- [ ] Backend starts without errors.
- [ ] `/api/v1/health` returns online status.
- [ ] React frontend starts.
- [ ] Frontend calls the health endpoint successfully.
- [ ] Dashboard displays backend status.
- [ ] VS Code extension launches.
- [ ] Analyze Current File command reads active file name.
- [ ] Initial Git commit is created.
- [ ] `.env`, virtual environment and `node_modules` are excluded from Git.

## 14.5 Suggested first commit
`chore: initialize REPOSYN web, API and VS Code extension`
