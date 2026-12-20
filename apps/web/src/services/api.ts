import axios, { AxiosError } from "axios";
import type {
  AnalysisJob,
  AnalyticsSummary,
  ApiErrorShape,
  ArchitectureDiagramResponse,
  AttackSimulationResponse,
  BlastRadiusResponse,
  ChatAskResponse,
  ChatMessageItem,
  CodeReviewResponse,
  CoverageGapResponse,
  DependencyGraphResponse,
  DependencyScanResponse,
  EvidenceTrailResponse,
  EvolutionTimelineResponse,
  ExplainFunctionResponse,
  FindingAssignmentOut,
  FindingCommentOut,
  FindingItem,
  FixPreviewResponse,
  HealthResponse,
  ProofModeResponse,
  ProviderSettingsResponse,
  PullRequestReviewResponse,
  RepoFileContentResponse,
  RepoFileSummary,
  RepoMindDocsResponse,
  Repository,
  RepositoryHealthResponse,
  RepositoryListResponse,
  ScanComparisonResponse,
  SymbolSearchEntry,
  TestSandboxRunResponse,
  TestSuggestionItem,
  TokenResponse,
  User,
  WorkspaceActivityOut,
  WorkspaceDetailResponse,
  WorkspaceMemberOut,
  WorkspaceOut,
  WorkspaceRole,
  AssignmentStatus,
} from "../types/api";

const baseURL = import.meta.env.VITE_API_BASE_URL || "/api/v1";

const api = axios.create({
  baseURL,
  timeout: 30000,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  try {
    const raw = localStorage.getItem("reposyn_auth");
    if (raw) {
      const parsed = JSON.parse(raw) as { state?: { token?: string | null } };
      const token = parsed?.state?.token;
      if (token) {
        config.headers.Authorization = `Bearer ${token}`;
      }
    }
  } catch {
    // Ignore storage parsing failures
  }
  return config;
});

export function extractApiError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axErr = error as AxiosError<ApiErrorShape>;
    if (axErr.response?.data?.error?.message) {
      return axErr.response.data.error.message;
    }
    if (typeof axErr.response?.data?.detail === "string") {
      return axErr.response.data.detail;
    }
    if (!axErr.response) {
      return "Unable to reach the REPOSYN API server. Ensure the backend is running on port 8000.";
    }
    return `Request failed (HTTP ${axErr.response.status}).`;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "An unexpected error occurred.";
}

export const checkBackend = async (): Promise<HealthResponse> => {
  const response = await api.get<HealthResponse>("/health");
  return response.data;
};

export const registerUser = async (payload: {
  name: string;
  email: string;
  password: string;
}): Promise<TokenResponse> => {
  const response = await api.post<TokenResponse>("/auth/register", payload);
  return response.data;
};

export const loginUser = async (payload: {
  email: string;
  password: string;
}): Promise<TokenResponse> => {
  const response = await api.post<TokenResponse>("/auth/login", payload);
  return response.data;
};

export const fetchCurrentUser = async (): Promise<User> => {
  const response = await api.get<User>("/auth/me");
  return response.data;
};

export const fetchProviderSettings = async (): Promise<ProviderSettingsResponse> => {
  const response = await api.get<ProviderSettingsResponse>("/auth/settings");
  return response.data;
};

export const updateProviderSettings = async (payload: {
  preferred_provider: string;
  preferred_model?: string | null;
  github_token?: string;
  clear_github_token?: boolean;
}): Promise<ProviderSettingsResponse> => {
  const response = await api.put<ProviderSettingsResponse>("/auth/settings", payload);
  return response.data;
};

export const connectRepository = async (payload: {
  repository_url: string;
  branch?: string;
}): Promise<Repository> => {
  const response = await api.post<Repository>("/repositories/connect", payload);
  return response.data;
};

export const fetchRepositories = async (): Promise<RepositoryListResponse> => {
  const response = await api.get<RepositoryListResponse>("/repositories", {
    params: { limit: 50 },
  });
  return response.data;
};

export const fetchRepository = async (repoId: string): Promise<Repository> => {
  const response = await api.get<Repository>(`/repositories/${repoId}`);
  return response.data;
};

export const switchRepositoryBranch = async (
  repoId: string,
  branch: string
): Promise<Repository> => {
  const response = await api.patch<Repository>(`/repositories/${repoId}/branch`, {
    branch,
  });
  return response.data;
};

export const indexRepository = async (
  repoId: string
): Promise<{ repository_id: string; status: string; message: string }> => {
  const response = await api.post(`/repositories/${repoId}/index`);
  return response.data;
};

export const fetchRepositoryFiles = async (
  repoId: string,
  params?: { search?: string; language?: string }
): Promise<{ repository_id: string; total: number; items: RepoFileSummary[] }> => {
  const response = await api.get(`/repositories/${repoId}/files`, { params });
  return response.data;
};

export const fetchRepositoryFileContent = async (
  repoId: string,
  path: string
): Promise<RepoFileContentResponse> => {
  const response = await api.get<RepoFileContentResponse>(
    `/repositories/${repoId}/files/content`,
    { params: { path } }
  );
  return response.data;
};

export const fetchRepositoryDependencies = async (
  repoId: string
): Promise<DependencyGraphResponse> => {
  const response = await api.get<DependencyGraphResponse>(
    `/repositories/${repoId}/dependencies`
  );
  return response.data;
};

export const askRepositoryChat = async (
  repoId: string,
  question: string
): Promise<ChatAskResponse> => {
  const response = await api.post<ChatAskResponse>(`/repositories/${repoId}/chat`, {
    question,
  });
  return response.data;
};

export const fetchRepositoryChatHistory = async (
  repoId: string
): Promise<{ repository_id: string; items: ChatMessageItem[] }> => {
  const response = await api.get(`/repositories/${repoId}/chat`);
  return response.data;
};

export const clearRepositoryChatHistory = async (repoId: string): Promise<void> => {
  await api.delete(`/repositories/${repoId}/chat`);
};

export const startRepositoryAnalysis = async (
  repoId: string,
  options?: {
    bug_detection?: boolean;
    security_analysis?: boolean;
    code_review?: boolean;
    test_generation?: boolean;
  }
): Promise<{ job_id: string; repository_id: string; status: string; message: string }> => {
  const response = await api.post(`/repositories/${repoId}/analyze`, {
    options: {
      bug_detection: options?.bug_detection ?? true,
      security_analysis: options?.security_analysis ?? true,
      code_review: options?.code_review ?? true,
      test_generation: options?.test_generation ?? true,
    },
  });
  return response.data;
};

export const fetchRepositoryJobs = async (
  repoId: string
): Promise<{ repository_id: string; total: number; items: AnalysisJob[] }> => {
  const response = await api.get(`/repositories/${repoId}/jobs`);
  return response.data;
};

export const fetchAnalysisJob = async (jobId: string): Promise<AnalysisJob> => {
  const response = await api.get<AnalysisJob>(`/analysis/${jobId}`);
  return response.data;
};

export const cancelAnalysisJob = async (jobId: string): Promise<AnalysisJob> => {
  const response = await api.post<AnalysisJob>(`/analysis/${jobId}/cancel`);
  return response.data;
};

export const fetchJobFindings = async (
  jobId: string,
  params?: { type?: string; severity?: string; file_path?: string; status?: string; limit?: number }
): Promise<{ job_id: string; total: number; items: FindingItem[] }> => {
  const response = await api.get(`/analysis/${jobId}/findings`, { params });
  return response.data;
};

export const updateFindingStatus = async (
  findingId: string,
  status: string
): Promise<FindingItem> => {
  const response = await api.patch<FindingItem>(`/findings/${findingId}`, { status });
  return response.data;
};

export const fetchJobTests = async (
  jobId: string
): Promise<{ job_id: string; total: number; items: TestSuggestionItem[] }> => {
  const response = await api.get(`/analysis/${jobId}/tests`);
  return response.data;
};

export const generateJobTests = async (
  jobId: string,
  payload?: { file_path?: string; function_name?: string }
): Promise<{ job_id: string; total: number; items: TestSuggestionItem[] }> => {
  const response = await api.post(`/analysis/${jobId}/generate-tests`, payload ?? {});
  return response.data;
};

export const runJobCodeReview = async (jobId: string): Promise<CodeReviewResponse> => {
  const response = await api.post<CodeReviewResponse>(`/analysis/${jobId}/review`);
  return response.data;
};

export const connectSampleRepository = async (): Promise<Repository> => {
  const response = await api.post<Repository>("/repositories/connect-sample");
  return response.data;
};

export const fetchRepositorySymbols = async (
  repoId: string,
  q?: string
): Promise<{ repository_id: string; total: number; items: SymbolSearchEntry[] }> => {
  const response = await api.get(`/repositories/${repoId}/symbols`, {
    params: q ? { q } : undefined,
  });
  return response.data;
};

export const fetchRepositoryArchitecture = async (
  repoId: string
): Promise<{
  repository_id: string;
  owner: string;
  name: string;
  branch: string;
  architecture: Record<string, unknown>;
  code_summary: Record<string, unknown>;
  dependency_summary: Record<string, unknown>;
}> => {
  const response = await api.get(`/repositories/${repoId}/architecture`);
  return response.data;
};

export const fetchRepositoryReport = async (
  repoId: string,
  format: "json" | "markdown" = "json"
): Promise<unknown> => {
  const response = await api.get(`/repositories/${repoId}/report`, {
    params: { format },
    responseType: format === "markdown" ? "text" : "json",
  });
  return response.data;
};

export const fetchAnalyticsSummary = async (): Promise<AnalyticsSummary> => {
  const response = await api.get<AnalyticsSummary>("/analytics/summary");
  return response.data;
};

export const deleteRepository = async (repoId: string): Promise<void> => {
  await api.delete(`/repositories/${repoId}`);
};

export const fetchJobEvidenceTrail = async (
  jobId: string
): Promise<EvidenceTrailResponse> => {
  const response = await api.get<EvidenceTrailResponse>(`/analysis/${jobId}/evidence-trail`);
  return response.data;
};

export const proveFindingInSandbox = async (
  jobId: string,
  findingId: string
): Promise<ProofModeResponse> => {
  const response = await api.post<ProofModeResponse>(
    `/analysis/${jobId}/findings/${findingId}/prove`
  );
  return response.data;
};

export const generateBugFixPreview = async (
  jobId: string,
  findingId: string
): Promise<FixPreviewResponse> => {
  const response = await api.post<FixPreviewResponse>(
    `/analysis/${jobId}/findings/${findingId}/fix-preview`
  );
  return response.data;
};

export const fetchBlastRadius = async (
  repoId: string,
  filePath: string,
  symbolName?: string,
  maxDepth = 3
): Promise<BlastRadiusResponse> => {
  const response = await api.get<BlastRadiusResponse>(`/repositories/${repoId}/blast-radius`, {
    params: {
      file_path: filePath,
      symbol_name: symbolName || undefined,
      max_depth: maxDepth,
    },
  });
  return response.data;
};

export const fetchRepositoryHealthScore = async (
  repoId: string
): Promise<RepositoryHealthResponse> => {
  const response = await api.get<RepositoryHealthResponse>(
    `/repositories/${repoId}/health-score`
  );
  return response.data;
};

export const fetchRepositoryEvolution = async (
  repoId: string
): Promise<EvolutionTimelineResponse> => {
  const response = await api.get<EvolutionTimelineResponse>(
    `/repositories/${repoId}/evolution`
  );
  return response.data;
};

export const fetchArchitectureDiagram = async (
  repoId: string
): Promise<ArchitectureDiagramResponse> => {
  const response = await api.get<ArchitectureDiagramResponse>(
    `/repositories/${repoId}/architecture-diagram`
  );
  return response.data;
};

export const generateRepoMindDocs = async (
  repoId: string
): Promise<RepoMindDocsResponse> => {
  const response = await api.post<RepoMindDocsResponse>(
    `/repositories/${repoId}/repomind/docs`
  );
  return response.data;
};

export const explainFunctionWithRepoMind = async (
  repoId: string,
  filePath: string,
  functionName: string
): Promise<ExplainFunctionResponse> => {
  const response = await api.post<ExplainFunctionResponse>(
    `/repositories/${repoId}/repomind/explain-function`,
    { file_path: filePath, function_name: functionName }
  );
  return response.data;
};

export const fetchCoverageGaps = async (
  repoId: string,
  jobId?: string
): Promise<CoverageGapResponse> => {
  const response = await api.get<CoverageGapResponse>(
    `/repositories/${repoId}/coverage-gaps`,
    { params: { job_id: jobId || undefined } }
  );
  return response.data;
};

export const generateRegressionTest = async (
  jobId: string,
  findingId: string
): Promise<TestSuggestionItem> => {
  const response = await api.post<TestSuggestionItem>(
    `/analysis/${jobId}/findings/${findingId}/regression-test`
  );
  return response.data;
};

export const runTestInSandbox = async (
  testId: string
): Promise<TestSandboxRunResponse> => {
  const response = await api.post<TestSandboxRunResponse>(
    `/tests/${testId}/run-sandbox`
  );
  return response.data;
};

export const runSecurityAttackSimulator = async (
  targets?: string[]
): Promise<AttackSimulationResponse> => {
  const response = await api.post<AttackSimulationResponse>(
    "/security/attack-simulator",
    targets ? { targets } : {}
  );
  return response.data;
};

export const fetchWorkspaces = async (): Promise<WorkspaceOut[]> => {
  const response = await api.get<WorkspaceOut[]>("/workspaces");
  return response.data;
};

export const createWorkspace = async (payload: {
  name: string;
  description?: string;
  repo_id?: string | null;
}): Promise<WorkspaceOut> => {
  const response = await api.post<WorkspaceOut>("/workspaces", payload);
  return response.data;
};

export const fetchWorkspaceDetail = async (
  workspaceId: string
): Promise<WorkspaceDetailResponse> => {
  const response = await api.get<WorkspaceDetailResponse>(`/workspaces/${workspaceId}`);
  return response.data;
};

export const addWorkspaceMember = async (
  workspaceId: string,
  email: string,
  role: WorkspaceRole
): Promise<WorkspaceMemberOut> => {
  const response = await api.post<WorkspaceMemberOut>(`/workspaces/${workspaceId}/members`, {
    email,
    role,
  });
  return response.data;
};

export const fetchWorkspaceAssignments = async (
  workspaceId: string
): Promise<FindingAssignmentOut[]> => {
  const response = await api.get<FindingAssignmentOut[]>(
    `/workspaces/${workspaceId}/assignments`
  );
  return response.data;
};

export const assignFindingToMember = async (
  workspaceId: string,
  findingId: string,
  assigneeUserId: string,
  status: AssignmentStatus = "open"
): Promise<FindingAssignmentOut> => {
  const response = await api.post<FindingAssignmentOut>(
    `/workspaces/${workspaceId}/findings/${findingId}/assign`,
    { assignee_user_id: assigneeUserId, status }
  );
  return response.data;
};

export const updateAssignmentStatus = async (
  workspaceId: string,
  findingId: string,
  status: AssignmentStatus
): Promise<FindingAssignmentOut> => {
  const response = await api.patch<FindingAssignmentOut>(
    `/workspaces/${workspaceId}/findings/${findingId}/status`,
    { status }
  );
  return response.data;
};

export const fetchFindingComments = async (
  workspaceId: string,
  findingId: string
): Promise<FindingCommentOut[]> => {
  const response = await api.get<FindingCommentOut[]>(
    `/workspaces/${workspaceId}/findings/${findingId}/comments`
  );
  return response.data;
};

export const addFindingComment = async (
  workspaceId: string,
  findingId: string,
  body: string
): Promise<FindingCommentOut> => {
  const response = await api.post<FindingCommentOut>(
    `/workspaces/${workspaceId}/findings/${findingId}/comments`,
    { body }
  );
  return response.data;
};

export const fetchWorkspaceActivities = async (
  workspaceId: string
): Promise<WorkspaceActivityOut[]> => {
  const response = await api.get<WorkspaceActivityOut[]>(
    `/workspaces/${workspaceId}/activities`
  );
  return response.data;
};

export const compareRepositoryScans = async (
  repoId: string,
  baseJobId: string,
  targetJobId: string
): Promise<ScanComparisonResponse> => {
  const response = await api.get<ScanComparisonResponse>(`/repositories/${repoId}/compare`, {
    params: {
      base_job_id: baseJobId,
      target_job_id: targetJobId,
    },
  });
  return response.data;
};

export const runDependencyScan = async (jobId: string): Promise<DependencyScanResponse> => {
  const response = await api.post<DependencyScanResponse>(`/analysis/${jobId}/dependency-scan`);
  return response.data;
};

export const reviewPullRequest = async (
  prUrl: string
): Promise<PullRequestReviewResponse> => {
  const response = await api.post<PullRequestReviewResponse>("/repositories/review-pr", {
    pr_url: prUrl,
  });
  return response.data;
};

export default api;
