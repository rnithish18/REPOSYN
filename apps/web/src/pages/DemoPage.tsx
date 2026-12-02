import React from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowLeft, Bot, Bug, ShieldCheck } from "lucide-react";
import { BrandLogo } from "../components/BrandLogo";

/**
 * Explicitly labeled Demo Snapshot route so visitors can inspect REPOSYN's output structure
 * without confusing demo fixture data with authenticated backend metrics.
 */
export const DemoPage: React.FC = () => {
  return (
    <div className="min-h-screen bg-[#090b0d] text-[#f4f6f7] flex flex-col">
      <header className="border-b border-[#222933] bg-[#0c0f13] px-6 h-16 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Link to="/" className="text-[#aab2b9] hover:text-white inline-flex items-center gap-1.5 text-sm">
            <ArrowLeft size={16} />
            <span>Back</span>
          </Link>
          <BrandLogo />
        </div>
        <span className="px-3 py-1 rounded-md bg-[#ff7a18]/15 border border-[#ff7a18]/40 text-[#ff7a18] text-xs font-mono-code font-semibold">
          DEMO FIXTURE PREVIEW
        </span>
      </header>

      <main className="max-w-6xl w-full mx-auto px-6 py-10 space-y-6">
        <div className="p-4 rounded-xl bg-[#11161c] border border-[#ff7a18]/40 flex items-start gap-3">
          <AlertTriangle size={18} className="text-[#ff7a18] shrink-0 mt-0.5" />
          <div className="text-sm text-[#aab2b9]">
            <span className="font-semibold text-white">Illustrative Demo Fixture:</span>{" "}
            This preview demonstrates how REPOSYN structures evidence-backed findings across
            agents. Sign in and connect a GitHub repository to run real analysis on live code.
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="p-5 rounded-xl bg-[#0f1318] border border-[#222933]">
            <div className="flex items-center gap-2 text-xs text-[#c7ff35] font-mono-code mb-2">
              <Bot size={14} /> REPOSITORY INTELLIGENCE
            </div>
            <h2 className="font-semibold text-white">Sample FastAPI Service</h2>
            <p className="mt-1.5 text-xs text-[#aab2b9]">
              Entry point <code className="text-white">app/main.py</code> mounts auth and repository routers with SQLAlchemy session injection.
            </p>
          </div>
          <div className="p-5 rounded-xl bg-[#0f1318] border border-[#222933]">
            <div className="flex items-center gap-2 text-xs text-[#ff7a18] font-mono-code mb-2">
              <Bug size={14} /> BUG HUNTER (MEDIUM)
            </div>
            <h2 className="font-semibold text-white">Unchecked divisor on empty list</h2>
            <p className="mt-1.5 text-xs text-[#aab2b9]">
              <code className="text-white">metrics.py:42</code> computes <code className="text-white">total / len(items)</code> without guarding empty input.
            </p>
          </div>
          <div className="p-5 rounded-xl bg-[#0f1318] border border-[#222933]">
            <div className="flex items-center gap-2 text-xs text-[#ff7a18] font-mono-code mb-2">
              <ShieldCheck size={14} /> SECURITY GUARDIAN (BANDIT B602)
            </div>
            <h2 className="font-semibold text-white">Subprocess invocation with shell=True</h2>
            <p className="mt-1.5 text-xs text-[#aab2b9]">
              <code className="text-white">runner.py:19</code> recommends argument list execution with <code className="text-white">shell=False</code>.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
};
