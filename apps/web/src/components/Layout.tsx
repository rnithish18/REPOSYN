import React, { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Bot,
  Bug,
  ChevronLeft,
  ChevronRight,
  FileCode2,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareCode,
  Settings,
  ShieldAlert,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { BrandLogo } from "./BrandLogo";
import { checkBackend } from "../services/api";
import { useAuthStore } from "../store/authStore";

const navItems = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/explorer", label: "Explorer", icon: FileCode2 },
  { to: "/agents", label: "AI Agents", icon: Bot },
  { to: "/bugs", label: "Bug Analysis", icon: Bug },
  { to: "/security", label: "Security", icon: ShieldAlert },
  { to: "/tests", label: "Test Gen", icon: FlaskConical },
  { to: "/review", label: "Code Review", icon: Sparkles },
  { to: "/chat", label: "Repo Chat", icon: MessageSquareCode },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/collaboration", label: "Collaboration", icon: Users },
  { to: "/settings", label: "Settings", icon: Settings },
];

export const Layout: React.FC = () => {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();
  const { user, logout } = useAuthStore();

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: checkBackend,
    refetchInterval: 30000,
    retry: 1,
  });

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const backendOnline = healthQuery.data?.status === "online";

  return (
    <div className="min-h-screen flex bg-[#090b0d] text-[#f4f6f7] overflow-x-hidden">
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 md:hidden"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 md:static ${
          collapsed ? "md:w-20" : "md:w-64"
        } w-64 shrink-0 border-r border-[#222933] bg-[#0c0f13] flex flex-col transition-transform md:transition-all duration-200 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        }`}
      >
        <div className="h-16 px-4 border-b border-[#222933] flex items-center justify-between">
          <NavLink to="/" className="focus:outline-none" onClick={() => setMobileOpen(false)}>
            <BrandLogo compact={collapsed} />
          </NavLink>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="md:hidden p-1.5 rounded-md border border-[#222933] text-[#aab2b9] hover:text-white"
            >
              <X size={16} />
            </button>
            <button
              type="button"
              onClick={() => setCollapsed((c) => !c)}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="hidden md:inline-flex p-1.5 rounded-md border border-[#222933] text-[#aab2b9] hover:text-white hover:border-[#323c4a] transition-colors"
            >
              {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
            </button>
          </div>
        </div>

        <nav className="flex-1 py-4 px-3 space-y-1 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                title={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors border ${
                    isActive
                      ? "bg-[#ff7a18]/12 text-[#ff7a18] border-[#ff7a18]/40"
                      : "text-[#aab2b9] border-transparent hover:bg-[#141920] hover:text-[#f4f6f7]"
                  }`
                }
              >
                <Icon size={18} className="shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-[#222933]">
          {!collapsed && user && (
            <div className="px-3 py-2 mb-2 rounded-lg bg-[#11161c] border border-[#222933]">
              <p className="text-xs font-medium text-[#f4f6f7] truncate">{user.name}</p>
              <p className="text-[11px] text-[#6f7883] truncate">{user.email}</p>
            </div>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg text-sm text-[#aab2b9] hover:text-white hover:bg-[#161c24] border border-transparent hover:border-[#222933] transition-colors"
          >
            <LogOut size={16} />
            {!collapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 px-4 md:px-6 border-b border-[#222933] bg-[#0c0f13] flex items-center justify-between gap-2">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="md:hidden p-1.5 rounded-md border border-[#222933] text-[#aab2b9] hover:text-white"
            >
              <Menu size={18} />
            </button>
            <span className="text-[10px] sm:text-xs font-mono-code tracking-widest uppercase text-[#6f7883] truncate">
              SCAN • ANALYZE • DETECT • EVOLVE
            </span>
          </div>
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-md bg-[#11161c] border border-[#222933] text-xs">
              <Activity
                size={14}
                className={
                  healthQuery.isLoading
                    ? "text-[#aab2b9]"
                    : backendOnline
                    ? "text-[#c7ff35]"
                    : "text-[#ff7a18]"
                }
              />
              <span className="text-[#aab2b9]">API:</span>
              <span
                className={
                  healthQuery.isLoading
                    ? "text-[#aab2b9]"
                    : backendOnline
                    ? "text-[#c7ff35] font-medium"
                    : "text-[#ff7a18] font-medium"
                }
              >
                {healthQuery.isLoading
                  ? "Checking..."
                  : backendOnline
                  ? "Online"
                  : healthQuery.isError
                  ? "Offline"
                  : healthQuery.data?.status ?? "Degraded"}
              </span>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
