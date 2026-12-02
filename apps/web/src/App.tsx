import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Layout } from "./components/Layout";
import { AuthPage } from "./pages/AuthPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DemoPage } from "./pages/DemoPage";
import { LandingPage } from "./pages/LandingPage";
import { PlaceholderWorkspacePage } from "./pages/PlaceholderWorkspacePage";
import { SettingsPage } from "./pages/SettingsPage";
import { useAuthStore } from "./store/authStore";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10000,
      refetchOnWindowFocus: false,
    },
  },
});

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const token = useAuthStore((s) => s.token);
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/demo" element={<DemoPage />} />
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />

      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route
          path="/explorer"
          element={
            <PlaceholderWorkspacePage
              title="Repository Explorer"
              phase="PHASE 2–3"
              description="Browse GitHub repository trees, view source in Monaco Editor, inspect AST/Tree-sitter symbols, and visualize NetworkX dependency graphs."
            />
          }
        />
        <Route
          path="/agents"
          element={
            <PlaceholderWorkspacePage
              title="AI Agent Workspace"
              phase="PHASE 5"
              description="Watch real-time LangGraph execution across Repository Intelligence, Bug Hunter, Security Guardian, Test Architect, and Code Review agents."
            />
          }
        />
        <Route
          path="/bugs"
          element={
            <PlaceholderWorkspacePage
              title="Bug Analysis"
              phase="PHASE 6–7"
              description="Inspect potential logic errors, boundary-condition risks, reproduction scenarios, and suggested minimal fixes with file and line evidence."
            />
          }
        />
        <Route
          path="/security"
          element={
            <PlaceholderWorkspacePage
              title="Security Analysis"
              phase="PHASE 6–7"
              description="Review Bandit, Semgrep, and detect-secrets results with secret redaction, severity filters, and actionable mitigations."
            />
          }
        />
        <Route
          path="/tests"
          element={
            <PlaceholderWorkspacePage
              title="Test Generation"
              phase="PHASE 6–7"
              description="Generate syntax-validated pytest and JavaScript unit tests covering edge cases, invalid inputs, and exceptions."
            />
          }
        />
        <Route
          path="/review"
          element={
            <PlaceholderWorkspacePage
              title="Code Review"
              phase="PHASE 6–7"
              description="Examine readability, duplication, complexity hotspots, naming clarity, and performance optimization suggestions."
            />
          }
        />
        <Route
          path="/chat"
          element={
            <PlaceholderWorkspacePage
              title="Repository Chatbot"
              phase="PHASE 4"
              description="Ask architecture and implementation questions grounded in ChromaDB vector retrieval with exact file and line citations."
            />
          }
        />
        <Route
          path="/analytics"
          element={
            <PlaceholderWorkspacePage
              title="Analytics & Reports"
              phase="PHASE 7"
              description="Track stored job history, severity distributions, scan durations, and export repository intelligence reports."
            />
          }
        />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  );
}
