# 10. API Specification

Base path: `/api/v1`. Use JSON request/response bodies. Protect user-specific endpoints with authentication and ownership checks.

## 10.1 Endpoints
| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | Create account |
| POST | `/auth/login` | Authenticate |
| POST | `/repositories/connect` | Connect GitHub repository |
| GET | `/repositories` | List user's repositories |
| GET | `/repositories/{id}` | Repository details |
| POST | `/repositories/{id}/index` | Start indexing |
| GET | `/repositories/{id}/dependencies` | Fetch dependency graph |
| POST | `/repositories/{id}/analyze` | Start analysis job |
| GET | `/analysis/{job_id}` | Job status and summary |
| GET | `/analysis/{job_id}/findings` | Findings with filters |
| POST | `/analysis/{job_id}/review` | Request code review |
| POST | `/analysis/{job_id}/generate-tests` | Generate test suggestions |
| POST | `/repositories/{id}/chat` | Ask repository question |
| GET | `/repositories/{id}/architecture` | Architecture summary |
| GET | `/repositories/{id}/report` | Retrieve/export report |

## 10.2 Start analysis request
```json
{
  "repository_url": "https://github.com/username/project",
  "branch": "main",
  "options": {
    "bug_detection": true,
    "security_analysis": true,
    "code_review": true,
    "test_generation": true
  }
}
```

## 10.3 Start analysis response
```json
{
  "job_id": "job_001",
  "status": "queued",
  "message": "Repository analysis started"
}
```

## 10.4 API behavior
- Return `202 Accepted` when a background job is queued.
- Use `400` for invalid input, `401` for unauthenticated, `403` for unauthorized, `404` for missing resources, `409` for conflicting state, `422` for schema validation and `500` for unexpected errors.
- Add pagination to repository, finding and job lists.
- Add rate limits to expensive analysis and chat endpoints.
- Provide consistent error shape with machine-readable code and safe message.
- Polling can be used first; Server-Sent Events/WebSockets can be added for live progress.
- Never expose raw stack traces, secrets or internal provider keys in API errors.
