import * as path from "path";

export interface HealthStatus {
  status: string;
  project: string;
  version?: string;
}

export interface VSCodeFinding {
  title: string;
  severity: string;
  type: string;
  category: string;
  description: string;
  file_path: string;
  line_start: number | null;
  line_end: number | null;
  evidence: string;
  recommendation: string;
  scanner_source: string;
  rule_id?: string | null;
}

export interface VSCodeFileAnalysisResult {
  file_path: string;
  language: string;
  findings: VSCodeFinding[];
  summary: string;
  provider_used: string;
}

export interface VSCodeExplainResult {
  file_path: string;
  language: string;
  explanation: string;
  provider_used: string;
  model_used?: string | null;
}

export interface VSCodeTestItem {
  file_path: string;
  function_name: string;
  framework: string;
  language: string;
  test_code: string;
  edge_cases: string[];
  validation_status: string;
  validation_error?: string | null;
}

export interface VSCodeTestsResult {
  file_path: string;
  language: string;
  tests: VSCodeTestItem[];
  provider_used: string;
}

export interface VSCodeWorkspaceAnalyzeResult {
  repository_id: string;
  job_id: string;
  status: string;
  files_indexed: number;
  files_skipped: number;
  message: string;
}

export interface AnalysisJobStatus {
  id: string;
  status: string;
  progress_pct: number;
  current_stage: string;
  summary?: {
    total_findings?: number;
    warnings?: string[];
  };
}

export interface FilePayload {
  file_path: string;
  language?: string;
  content: string;
  selection?: string;
  line_start?: number;
  line_end?: number;
}

export class ReposynApiError extends Error {
  constructor(message: string, public readonly statusCode?: number) {
    super(message);
  }
}

export class ReposynClient {
  constructor(
    private readonly baseUrl: string,
    private readonly token?: string
  ) {}

  private cleanBase(): string {
    return this.baseUrl.replace(/\/+$/, "");
  }

  private async request<T>(
    endpoint: string,
    method: "GET" | "POST",
    body?: unknown
  ): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };
    if (this.token) {
      headers.Authorization = `Bearer ${this.token}`;
    }

    let response: Response;
    try {
      response = await fetch(`${this.cleanBase()}${endpoint}`, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Network error";
      throw new ReposynApiError(
        `Unable to reach REPOSYN backend at ${this.cleanBase()}: ${msg}`
      );
    }

    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const parsed = (await response.json()) as { error?: { message?: string } };
        if (parsed?.error?.message) {
          detail = parsed.error.message;
        }
      } catch {
        // Ignore JSON parse errors on error payloads
      }
      throw new ReposynApiError(detail, response.status);
    }

    return (await response.json()) as T;
  }

  checkHealth(): Promise<HealthStatus> {
    return this.request<HealthStatus>("/health", "GET");
  }

  login(email: string, password: string): Promise<{ access_token: string; user: { name: string; email: string } }> {
    return this.request("/auth/login", "POST", { email, password });
  }

  analyzeFile(payload: FilePayload): Promise<VSCodeFileAnalysisResult> {
    return this.request("/vscode/analyze-file", "POST", payload);
  }

  findBugs(payload: FilePayload): Promise<VSCodeFileAnalysisResult> {
    return this.request("/vscode/find-bugs", "POST", payload);
  }

  reviewFile(payload: FilePayload): Promise<VSCodeFileAnalysisResult> {
    return this.request("/vscode/review-file", "POST", payload);
  }

  explainCode(payload: FilePayload): Promise<VSCodeExplainResult> {
    return this.request("/vscode/explain", "POST", payload);
  }

  generateTests(payload: FilePayload): Promise<VSCodeTestsResult> {
    return this.request("/vscode/generate-tests", "POST", payload);
  }

  analyzeWorkspace(payload: {
    workspace_name: string;
    consent_confirmed: boolean;
    files: Array<{ file_path: string; content: string }>;
  }): Promise<VSCodeWorkspaceAnalyzeResult> {
    return this.request("/vscode/analyze-workspace", "POST", payload);
  }

  getAnalysisJob(jobId: string): Promise<AnalysisJobStatus> {
    return this.request(`/analysis/${jobId}`, "GET");
  }

  getJobFindings(jobId: string): Promise<{ job_id: string; total: number; items: VSCodeFinding[] }> {
    return this.request(`/analysis/${jobId}/findings?limit=150`, "GET");
  }
}

const IGNORED_SEGMENTS = new Set([
  ".git",
  "node_modules",
  ".venv",
  "venv",
  "__pycache__",
  "dist",
  "build",
  "out",
  ".pytest_cache",
  "chroma_data",
]);

const ALLOWED_EXTS = new Set([
  ".py",
  ".js",
  ".jsx",
  ".mjs",
  ".cjs",
  ".ts",
  ".tsx",
  ".json",
  ".yml",
  ".yaml",
  ".md",
  ".sql",
]);

export function filterWorkspaceCandidatePaths(
  relativePaths: string[],
  maxFiles: number
): string[] {
  const safe: string[] = [];
  for (const rel of relativePaths) {
    const normalized = rel.replace(/\\/g, "/");
    const parts = normalized.split("/");
    if (parts.some((p) => IGNORED_SEGMENTS.has(p))) {
      continue;
    }
    const base = path.posix.basename(normalized).toLowerCase();
    if (
      base === ".env" ||
      (base.startsWith(".env.") && base !== ".env.example") ||
      base.endsWith(".pem") ||
      base.endsWith(".key") ||
      base === "package-lock.json" ||
      base === "yarn.lock"
    ) {
      continue;
    }
    const ext = path.posix.extname(base);
    if (!ALLOWED_EXTS.has(ext)) {
      continue;
    }
    safe.push(normalized);
    if (safe.length >= maxFiles) {
      break;
    }
  }
  return safe;
}

export interface DiagnosticDescriptor {
  filePath: string;
  startLineZeroBased: number;
  endLineZeroBased: number;
  severity: "error" | "warning" | "info";
  message: string;
  code: string;
}

export function mapFindingsToDiagnosticDescriptors(
  findings: VSCodeFinding[]
): DiagnosticDescriptor[] {
  return findings.map((f) => {
    const startZero = Math.max(0, (f.line_start ?? 1) - 1);
    const endZero = Math.max(startZero, (f.line_end ?? f.line_start ?? 1) - 1);
    const sevLower = f.severity.toLowerCase();
    const severity: "error" | "warning" | "info" =
      sevLower === "critical" || sevLower === "high"
        ? "error"
        : sevLower === "medium"
        ? "warning"
        : "info";

    return {
      filePath: f.file_path,
      startLineZeroBased: startZero,
      endLineZeroBased: endZero,
      severity,
      message: `${f.title}${f.recommendation ? ` — ${f.recommendation}` : ""}`,
      code: f.rule_id || f.scanner_source,
    };
  });
}

export function summarizeActiveFile(filePath: string, content: string): {
  fileName: string;
  languageHint: string;
  lineCount: number;
} {
  const ext = path.extname(filePath).toLowerCase();
  const languageHint =
    ext === ".py"
      ? "python"
      : ext === ".js" || ext === ".jsx"
      ? "javascript"
      : ext === ".ts" || ext === ".tsx"
      ? "typescript"
      : "other";
  const lineCount = content ? content.split(/\r?\n/).length : 0;
  return {
    fileName: path.basename(filePath),
    languageHint,
    lineCount,
  };
}
