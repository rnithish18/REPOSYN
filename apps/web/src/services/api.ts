import axios, { AxiosError } from "axios";
import type {
  ApiErrorShape,
  HealthResponse,
  ProviderSettingsResponse,
  TokenResponse,
  User,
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

export default api;
