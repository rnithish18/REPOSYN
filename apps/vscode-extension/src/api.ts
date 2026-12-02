import * as path from "path";

export interface HealthStatus {
  status: string;
  project: string;
  version?: string;
}

export class ReposynClient {
  constructor(
    private readonly baseUrl: string,
    private readonly token?: string
  ) {}

  async checkHealth(): Promise<HealthStatus> {
    const cleanBase = this.baseUrl.replace(/\/+$/, "");
    const response = await fetch(`${cleanBase}/health`, {
      method: "GET",
      headers: this.buildHeaders(),
    });
    if (!response.ok) {
      throw new Error(`REPOSYN backend returned HTTP ${response.status}`);
    }
    return (await response.json()) as HealthStatus;
  }

  private buildHeaders(): Record<string, string> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };
    if (this.token) {
      headers.Authorization = `Bearer ${this.token}`;
    }
    return headers;
  }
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
