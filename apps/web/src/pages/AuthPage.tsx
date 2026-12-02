import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowRight, Eye, EyeOff, Lock, Mail, User as UserIcon } from "lucide-react";
import { BrandLogo } from "../components/BrandLogo";
import { extractApiError, loginUser, registerUser } from "../services/api";
import { useAuthStore } from "../store/authStore";

interface AuthPageProps {
  mode: "login" | "register";
}

export const AuthPage: React.FC<AuthPageProps> = ({ mode }) => {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isRegister = mode === "register";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (isRegister && name.trim().length < 2) {
      setError("Please enter your name (at least 2 characters).");
      return;
    }
    if (!email.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 8 && isRegister) {
      setError("Password must be at least 8 characters long.");
      return;
    }

    setSubmitting(true);
    try {
      const response = isRegister
        ? await registerUser({ name: name.trim(), email: email.trim(), password })
        : await loginUser({ email: email.trim(), password });
      setSession(response.access_token, response.user);
      navigate("/dashboard");
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#090b0d] text-[#f4f6f7] flex flex-col items-center justify-center px-4 py-12">
      <Link to="/" className="mb-8 focus:outline-none">
        <BrandLogo showTagline />
      </Link>

      <div className="w-full max-w-md rounded-xl bg-[#0f1318] border border-[#222933] p-7">
        <h1 className="font-display text-2xl font-bold text-white">
          {isRegister ? "Create your REPOSYN account" : "Sign in to REPOSYN"}
        </h1>
        <p className="mt-1.5 text-sm text-[#aab2b9]">
          {isRegister
            ? "Connect GitHub repositories and run isolated multi-agent intelligence."
            : "Access your connected repositories, findings, and analysis history."}
        </p>

        {error && (
          <div
            role="alert"
            className="mt-5 p-3.5 rounded-lg bg-[#ff7a18]/10 border border-[#ff7a18]/40 text-sm text-[#ffb380] flex items-start gap-2.5"
          >
            <AlertCircle size={17} className="shrink-0 mt-0.5 text-[#ff7a18]" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          {isRegister && (
            <div>
              <label htmlFor="name" className="block text-xs font-medium text-[#aab2b9] mb-1.5">
                Full Name
              </label>
              <div className="relative">
                <UserIcon
                  size={16}
                  className="absolute left-3 top-1/2 -translate-y-1/2 text-[#6f7883]"
                />
                <input
                  id="name"
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Alex Rivera"
                  className="w-full pl-9 pr-3 py-2.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white placeholder-[#6f7883] focus:outline-none focus:border-[#ff7a18]"
                />
              </div>
            </div>
          )}

          <div>
            <label htmlFor="email" className="block text-xs font-medium text-[#aab2b9] mb-1.5">
              Email Address
            </label>
            <div className="relative">
              <Mail
                size={16}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-[#6f7883]"
              />
              <input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="developer@example.com"
                className="w-full pl-9 pr-3 py-2.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white placeholder-[#6f7883] focus:outline-none focus:border-[#ff7a18]"
              />
            </div>
          </div>

          <div>
            <label htmlFor="password" className="block text-xs font-medium text-[#aab2b9] mb-1.5">
              Password
            </label>
            <div className="relative">
              <Lock
                size={16}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-[#6f7883]"
              />
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={isRegister ? "Minimum 8 characters" : "Enter your password"}
                className="w-full pl-9 pr-10 py-2.5 rounded-lg bg-[#090b0d] border border-[#222933] text-sm text-white placeholder-[#6f7883] focus:outline-none focus:border-[#ff7a18]"
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-[#6f7883] hover:text-[#aab2b9]"
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 px-4 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-60 text-[#090b0d] font-semibold text-sm transition-colors inline-flex items-center justify-center gap-2"
          >
            <span>
              {submitting
                ? isRegister
                  ? "Creating account..."
                  : "Signing in..."
                : isRegister
                ? "Create Account"
                : "Sign In"}
            </span>
            <ArrowRight size={16} />
          </button>
        </form>

        <div className="mt-6 pt-5 border-t border-[#222933] text-center text-xs text-[#aab2b9]">
          {isRegister ? (
            <>
              Already have an account?{" "}
              <Link to="/login" className="text-[#c7ff35] hover:underline font-medium">
                Sign in
              </Link>
            </>
          ) : (
            <>
              New to REPOSYN?{" "}
              <Link to="/register" className="text-[#c7ff35] hover:underline font-medium">
                Create an account
              </Link>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
