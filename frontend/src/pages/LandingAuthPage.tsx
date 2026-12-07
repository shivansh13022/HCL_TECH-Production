import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ArrowRight, Eye, EyeOff, Github, Globe2, LockKeyhole, Sparkles } from "lucide-react";
import { apiClient, getStoredToken, setStoredToken } from "../api/client";
import { setStoredUser, takeOAuthError } from "../lib/auth";
import { ARTEFACT_CATEGORIES } from "../lib/artefacts";
import { ThemeToggle } from "../components/ThemeToggle";

type AuthMode = "login" | "signup";

export function LandingAuthPage() {
  const navigate = useNavigate();
  const [mode, setMode] = useState<AuthMode>("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const oauthError = takeOAuthError();
    if (oauthError) setError(oauthError);
  }, []);

  if (getStoredToken()) {
    return <Navigate to="/ingest" replace />;
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === "signup") {
        await apiClient.register(username, email, password);
      }
      const response = await apiClient.login(username, password);
      setStoredToken(response.access_token);
      setStoredUser(username);
      navigate("/ingest", { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  function startOAuth(provider: "github" | "google") {
    const base = import.meta.env.VITE_API_BASE_URL ?? "";
    const redirectUri = encodeURIComponent(window.location.origin + "/oauth/callback");
    window.location.assign(
      `${base}/api/auth/oauth/${provider}?redirect_uri=${redirectUri}`,
    );
  }

  return (
    <div className="relative min-h-screen bg-app text-ink">
      <div className="absolute right-4 top-4 z-10">
        <ThemeToggle />
      </div>

      <div className="mx-auto grid min-h-screen max-w-7xl gap-8 px-5 py-10 lg:grid-cols-[1.15fr_0.85fr] lg:py-16">
        <section className="flex flex-col justify-center">
          <div className="mb-6 inline-flex w-fit items-center gap-2 rounded-full bg-brand-soft px-3 py-1 text-xs font-medium text-brand">
            <Sparkles size={13} /> Multimodal Agentic RAG
          </div>
          <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">About CodeSense</h1>
          <p className="mt-4 max-w-2xl text-base leading-relaxed text-muted">
            CodeSense ingests a repository and reasons over source code, architecture diagrams,
            API specifications, SQL schemas, logs, and test reports together. Every answer carries
            verifiable file-path and line-level citations, so engineering decisions stay grounded
            in evidence instead of guesswork.
          </p>
          <p className="mt-3 max-w-2xl text-sm leading-relaxed text-muted">
            Ask cross-modal questions, trace module relationships, inspect diagrams, review
            possible errors, and generate unit tests for human review — all from one workspace.
          </p>

          <div className="mt-8">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted">
              8 supported file categories
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              {ARTEFACT_CATEGORIES.map((category) => (
                <span key={category.id} className="cs-pill">
                  {category.label}
                </span>
              ))}
            </div>
          </div>
        </section>

        <section className="flex items-center justify-center">
          <div className="w-full max-w-md rounded-2xl border border-edge bg-surface p-6 shadow-xl">
            <h2 className="text-xl font-semibold">Welcome to CodeSense</h2>
            <p className="mt-1 text-sm text-muted">Sign in to analyze your codebase.</p>

            <div className="mt-6 grid grid-cols-2 gap-1 rounded-lg bg-surface-alt p-1">
              {(["login", "signup"] as const).map((value) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => {
                    setMode(value);
                    setError(null);
                  }}
                  className={`rounded-md py-1.5 text-sm font-medium ${
                    mode === value ? "bg-surface text-brand shadow" : "text-muted hover:text-ink"
                  }`}
                >
                  {value === "login" ? "Login" : "Sign Up"}
                </button>
              ))}
            </div>

            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              <label className="block text-xs font-medium text-muted">
                Username
                <input
                  required
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  className="cs-input mt-1"
                  placeholder="developer"
                />
              </label>
              {mode === "signup" && (
                <label className="block text-xs font-medium text-muted">
                  Email
                  <input
                    required
                    type="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    className="cs-input mt-1"
                    placeholder="dev@example.com"
                  />
                </label>
              )}
              <div>
                <label htmlFor="codesense-password" className="block text-xs font-medium text-muted">
                  Password
                </label>
                <div className="relative mt-1">
                  <input
                    id="codesense-password"
                    required
                    type={showPassword ? "text" : "password"}
                    minLength={8}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    className="cs-input pr-10"
                    placeholder="At least 8 characters"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((visible) => !visible)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    title={showPassword ? "Hide password" : "Show password"}
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-muted hover:text-ink"
                  >
                    {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                  </button>
                </div>
              </div>

              {error && (
                <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-500">
                  {error}
                </div>
              )}

              <button type="submit" disabled={loading} className="cs-btn w-full">
                <LockKeyhole size={14} />
                {loading
                  ? "Please wait..."
                  : mode === "login"
                    ? "Sign In"
                    : "Create Account & Sign In"}
                <ArrowRight size={14} />
              </button>
            </form>

            <div className="my-5 flex items-center gap-3">
              <span className="h-px flex-1 bg-edge" />
              <span className="text-xs text-muted">Or continue with</span>
              <span className="h-px flex-1 bg-edge" />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <button type="button" onClick={() => startOAuth("github")} className="cs-btn-ghost">
                <Github size={15} /> GitHub
              </button>
              <button type="button" onClick={() => startOAuth("google")} className="cs-btn-ghost">
                <Globe2 size={15} /> Google
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
