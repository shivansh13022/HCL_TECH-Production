import { useNavigate } from "react-router-dom";
import { LogOut, Plus, Sparkles } from "lucide-react";
import { apiClient, getStoredToken, setStoredToken } from "../api/client";
import { setStoredUser } from "../lib/auth";
import { ThemeToggle } from "./ThemeToggle";

interface TopNavProps {
  repoId?: string;
}

export function TopNav({ repoId }: TopNavProps) {
  const navigate = useNavigate();

  async function handleLogout() {
    const token = getStoredToken();
    if (token) {
      await apiClient.logout(token).catch(() => undefined);
    } else {
      setStoredToken(null);
    }
    setStoredUser(null);
    navigate("/", { replace: true });
  }

  return (
    <header className="sticky top-0 z-30 border-b border-edge bg-surface/95 backdrop-blur">
      <div className="flex w-full flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={() => navigate("/ingest")}
            className="flex items-center gap-2 text-ink"
          >
            <Sparkles size={18} className="text-brand" />
            <span className="text-lg font-bold tracking-tight">CodeSense</span>
          </button>
          <span className="cs-badge hidden sm:inline">Multimodal Agentic RAG</span>
          {repoId && (
            <span
              className="max-w-[16rem] truncate rounded-md bg-brand-soft px-2 py-1 font-mono text-xs text-brand"
              title={repoId}
            >
              {repoId}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <button type="button" onClick={() => navigate("/ingest")} className="cs-btn-ghost">
            <Plus size={14} />
            <span className="hidden sm:inline">New Repo</span>
          </button>
          <button type="button" onClick={handleLogout} className="cs-btn-ghost">
            <LogOut size={14} />
            <span className="hidden sm:inline">Logout</span>
          </button>
        </div>
      </div>
    </header>
  );
}
