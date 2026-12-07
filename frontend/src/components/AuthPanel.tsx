import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";

interface AuthPanelProps {
  onAuthenticated: (token: string, username: string) => void;
}

export function AuthPanel({ onAuthenticated }: AuthPanelProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === "register") {
        await apiClient.register(username, email, password);
      }
      const tokenResp = await apiClient.login(username, password);
      onAuthenticated(tokenResp.access_token, username);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto mt-16 max-w-md rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-xl">
      <h1 className="text-xl font-semibold text-white">CodeSense</h1>
      <p className="mt-1 text-sm text-slate-400">
        {mode === "login" ? "Sign in to analyze repositories" : "Create a developer account"}
      </p>

      <form onSubmit={handleSubmit} className="mt-5 space-y-4">
        <div>
          <label className="block text-xs font-medium text-slate-300">Username</label>
          <input
            required
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
            placeholder="dev1"
          />
        </div>

        {mode === "register" && (
          <div>
            <label className="block text-xs font-medium text-slate-300">Email</label>
            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              placeholder="dev1@example.com"
            />
          </div>
        )}

        <div>
          <label className="block text-xs font-medium text-slate-300">Password</label>
          <input
            required
            type="password"
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
            placeholder="Minimum 8 characters"
          />
        </div>

        {error && (
          <div className="rounded-lg border border-red-800 bg-red-950/60 px-3 py-2 text-xs text-red-300">
            {error}
          </div>
        )}

        <button
          disabled={loading}
          type="submit"
          className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          {loading ? "Please wait..." : mode === "login" ? "Sign In" : "Register & Sign In"}
        </button>
      </form>

      <button
        type="button"
        onClick={() => {
          setMode(mode === "login" ? "register" : "login");
          setError(null);
        }}
        className="mt-4 text-xs text-indigo-400 hover:underline"
      >
        {mode === "login" ? "Need an account? Register" : "Already registered? Sign in"}
      </button>
    </div>
  );
}
