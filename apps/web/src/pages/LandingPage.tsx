import React from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowRight,
  Bot,
  Bug,
  FileCode2,
  FlaskConical,
  GitBranch,
  Lock,
  Network,
  SearchCode,
  ShieldCheck,
  Sparkles,
  Terminal,
} from "lucide-react";
import { BrandLogo } from "../components/BrandLogo";
import { useAuthStore } from "../store/authStore";

const agents = [
  {
    name: "Repository Intelligence",
    role: "Architecture & Dependency Mapping",
    icon: Network,
    summary:
      "Parses Python AST and JavaScript Tree-sitter modules, maps imports with NetworkX, identifies entry points, and answers codebase questions with exact file citations.",
  },
  {
    name: "Bug Hunter",
    role: "Logic, Boundary & State Analysis",
    icon: Bug,
    summary:
      "Inspects boundary checks, None/null guards, exception handling, and scanner signals to surface potential defects with concrete evidence and reproduction scenarios.",
  },
  {
    name: "Security Guardian",
    role: "Static Security & Secret Redaction",
    icon: ShieldCheck,
    summary:
      "Integrates Bandit, Semgrep, and detect-secrets to identify injection vectors, unsafe subprocesses, and leaked credentials while redacting secret values automatically.",
  },
  {
    name: "Test Architect",
    role: "Edge-Case & Syntax-Validated Tests",
    icon: FlaskConical,
    summary:
      "Generates pytest and JavaScript test suites covering normal, boundary, invalid-input, and failure paths, with server-side syntax validation.",
  },
  {
    name: "Code Review",
    role: "Maintainability & Complexity Review",
    icon: Sparkles,
    summary:
      "Evaluates readability, duplicate blocks, cyclomatic complexity, naming clarity, and documentation gaps—separating style advice from defects.",
  },
];

const workflowSteps = [
  { step: "01", title: "Connect Repository", detail: "Validate GitHub URL & branch or link VS Code workspace" },
  { step: "02", title: "Parse & Index", detail: "Python AST, Tree-sitter JS, NetworkX graph & ChromaDB chunks" },
  { step: "03", title: "Static Scans", detail: "Deterministic Ruff, Bandit, Semgrep & detect-secrets pass" },
  { step: "04", title: "LangGraph Agents", detail: "Parallel 5-agent analysis with typed schema validation" },
  { step: "05", title: "Evidence Report", detail: "Deduplicated findings, tests, grounded Q&A & exports" },
];

export const LandingPage: React.FC = () => {
  const token = useAuthStore((s) => s.token);

  return (
    <div className="min-h-screen bg-[#090b0d] text-[#f4f6f7] flex flex-col overflow-x-hidden">
      <header className="border-b border-[#222933] bg-[#090b0d]/95 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-18 flex items-center justify-between gap-2">
          <BrandLogo showTagline />
          <nav className="hidden md:flex items-center gap-7 text-sm text-[#aab2b9]">
            <a href="#features" className="hover:text-white transition-colors">
              Features
            </a>
            <a href="#agents" className="hover:text-white transition-colors">
              Five Agents
            </a>
            <a href="#workflow" className="hover:text-white transition-colors">
              Workflow
            </a>
            <a href="#security" className="hover:text-white transition-colors">
              Security
            </a>
          </nav>
          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <Link
              to="/demo"
              className="hidden sm:inline-flex px-4 py-2 rounded-lg border border-[#222933] text-sm font-medium text-[#aab2b9] hover:text-white hover:border-[#323c4a] transition-colors"
            >
              Explore Demo
            </Link>
            <Link
              to={token ? "/dashboard" : "/login"}
              className="px-3 sm:px-4 py-2 rounded-lg bg-[#ff7a18] text-[#090b0d] text-xs sm:text-sm font-semibold hover:bg-[#ff8c38] transition-colors inline-flex items-center gap-1.5 sm:gap-2"
            >
              <span>{token ? "Open Workspace" : "Connect GitHub"}</span>
              <ArrowRight size={15} />
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero */}
        <section className="max-w-7xl mx-auto px-6 pt-20 pb-16 border-b border-[#222933]">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
            className="max-w-3xl"
          >
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-md bg-[#11161c] border border-[#222933] text-xs font-mono-code text-[#c7ff35] mb-6">
              <span>SCAN • ANALYZE • DETECT • EVOLVE</span>
            </div>
            <h1 className="font-display text-4xl sm:text-6xl font-bold tracking-tight text-white leading-[1.08]">
              Your Repository. <span className="text-[#c7ff35]">Understood.</span>
            </h1>
            <p className="mt-6 text-lg text-[#aab2b9] leading-relaxed max-w-2xl">
              Go beyond code search. Understand architecture, uncover potential bugs,
              strengthen security and improve your software with specialized AI agents
              grounded in AST parsing, dependency graphs, and deterministic static analysis.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-4">
              <Link
                to={token ? "/dashboard" : "/register"}
                className="px-6 py-3 rounded-lg bg-[#ff7a18] text-[#090b0d] font-semibold text-sm hover:bg-[#ff8c38] transition-colors inline-flex items-center gap-2"
              >
                <GitBranch size={17} />
                <span>Connect GitHub Repository</span>
              </Link>
              <Link
                to="/demo"
                className="px-6 py-3 rounded-lg bg-[#11161c] border border-[#2a3340] text-[#f4f6f7] font-medium text-sm hover:border-[#c7ff35]/60 hover:text-[#c7ff35] transition-colors inline-flex items-center gap-2"
              >
                <Terminal size={17} />
                <span>Explore Demo</span>
              </Link>
            </div>
          </motion.div>
        </section>

        {/* Core Capabilities */}
        <section id="features" className="max-w-7xl mx-auto px-6 py-16 border-b border-[#222933]">
          <div className="mb-10">
            <h2 className="font-display text-2xl font-bold text-white">
              Engineered for Real Codebases
            </h2>
            <p className="mt-2 text-sm text-[#aab2b9]">
              Every claim is backed by parsed symbols, dependency edges, retrieved chunks, or scanner output.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="p-6 rounded-xl bg-[#0f1318] border border-[#222933]">
              <FileCode2 size={22} className="text-[#ff7a18] mb-4" />
              <h3 className="font-semibold text-white">Syntax-Aware Code Intelligence</h3>
              <p className="mt-2 text-sm text-[#aab2b9] leading-relaxed">
                Python AST and Tree-sitter JavaScript parsers extract classes, functions, imports, and exact line ranges into PostgreSQL and NetworkX graphs.
              </p>
            </div>
            <div className="p-6 rounded-xl bg-[#0f1318] border border-[#222933]">
              <SearchCode size={22} className="text-[#c7ff35] mb-4" />
              <h3 className="font-semibold text-white">Evidence-Grounded RAG Chat</h3>
              <p className="mt-2 text-sm text-[#aab2b9] leading-relaxed">
                Semantic code chunking indexed in ChromaDB powers architecture Q&A with clickable file paths and line citations—never fabricated answers.
              </p>
            </div>
            <div className="p-6 rounded-xl bg-[#0f1318] border border-[#222933]">
              <Bot size={22} className="text-[#ff7a18] mb-4" />
              <h3 className="font-semibold text-white">Web Dashboard & VS Code Extension</h3>
              <p className="mt-2 text-sm text-[#aab2b9] leading-relaxed">
                Analyze public or authorized GitHub repos in the browser, or inspect active files and selections directly from VS Code commands.
              </p>
            </div>
          </div>
        </section>

        {/* Five Agents */}
        <section id="agents" className="max-w-7xl mx-auto px-6 py-16 border-b border-[#222933]">
          <div className="mb-10">
            <h2 className="font-display text-2xl font-bold text-white">
              Five Specialized LangGraph Agents
            </h2>
            <p className="mt-2 text-sm text-[#aab2b9]">
              Distinct logical workflows with typed state, isolated tool inputs, and Pydantic-validated findings.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {agents.map((agent) => {
              const Icon = agent.icon;
              return (
                <div
                  key={agent.name}
                  className="p-5 rounded-xl bg-[#0f1318] border border-[#222933] hover:border-[#323c4a] transition-colors"
                >
                  <div className="flex items-center gap-3 mb-3">
                    <div className="p-2 rounded-lg bg-[#161c24] border border-[#222933] text-[#ff7a18]">
                      <Icon size={18} />
                    </div>
                    <div>
                      <h3 className="font-semibold text-white text-sm">{agent.name}</h3>
                      <p className="text-xs text-[#c7ff35]">{agent.role}</p>
                    </div>
                  </div>
                  <p className="text-sm text-[#aab2b9] leading-relaxed">{agent.summary}</p>
                </div>
              );
            })}
          </div>
        </section>

        {/* Workflow */}
        <section id="workflow" className="max-w-7xl mx-auto px-6 py-16 border-b border-[#222933]">
          <h2 className="font-display text-2xl font-bold text-white mb-8">
            Deterministic + Agentic Pipeline
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {workflowSteps.map((item) => (
              <div
                key={item.step}
                className="p-4 rounded-xl bg-[#0f1318] border border-[#222933]"
              >
                <span className="font-mono-code text-xs font-semibold text-[#ff7a18]">
                  STAGE {item.step}
                </span>
                <h3 className="mt-2 text-sm font-semibold text-white">{item.title}</h3>
                <p className="mt-1.5 text-xs text-[#aab2b9] leading-relaxed">{item.detail}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Security & Stack */}
        <section id="security" className="max-w-7xl mx-auto px-6 py-16">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <div className="p-6 rounded-xl bg-[#0f1318] border border-[#222933]">
              <div className="flex items-center gap-2.5 text-[#c7ff35] mb-3">
                <Lock size={18} />
                <h2 className="font-display text-lg font-bold text-white">
                  Security-First Architecture
                </h2>
              </div>
              <ul className="space-y-2.5 text-sm text-[#aab2b9]">
                <li>• Untrusted repository code is never executed on the API server.</li>
                <li>• Source files and READMEs are delimited as data to block prompt injection.</li>
                <li>• Secret values detected in files or logs are automatically redacted.</li>
                <li>• Path traversal checks, file-size limits, and strict user ownership enforcement.</li>
                <li>• Supports hosted Groq inference or offline local Ollama fallback.</li>
              </ul>
            </div>

            <div className="p-6 rounded-xl bg-[#0f1318] border border-[#222933]">
              <h2 className="font-display text-lg font-bold text-white mb-4">
                Open-Source Technology Stack
              </h2>
              <div className="flex flex-wrap gap-2 text-xs font-mono-code">
                {[
                  "React 19",
                  "TypeScript",
                  "Tailwind CSS",
                  "Monaco Editor",
                  "@xyflow/react",
                  "FastAPI",
                  "PostgreSQL",
                  "LangGraph",
                  "ChromaDB",
                  "Python AST",
                  "Tree-sitter",
                  "NetworkX",
                  "Ruff",
                  "Bandit",
                  "Semgrep",
                  "detect-secrets",
                  "Groq / Ollama",
                  "VS Code API",
                ].map((tech) => (
                  <span
                    key={tech}
                    className="px-2.5 py-1 rounded bg-[#151b22] border border-[#222933] text-[#aab2b9]"
                  >
                    {tech}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[#222933] py-6 px-6 text-xs text-[#6f7883]">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>REPOSYN — Agentic AI Repository Intelligence Platform</span>
          <span>SCAN • ANALYZE • DETECT • EVOLVE</span>
        </div>
      </footer>
    </div>
  );
};
