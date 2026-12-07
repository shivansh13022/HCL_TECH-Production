import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { LogOut, Plus, Sparkles } from "lucide-react";
import { apiClient, getStoredToken, setStoredToken } from "../api/client";
import { setStoredUser } from "../lib/auth";
import { ThemeToggle } from "./ThemeToggle";

interface TopNavProps {
  repoId?: string;
  centerSlot?: ReactNode;
  rightSlot?: ReactNode;
}

export function TopNav({ repoId, centerSlot, rightSlot }: TopNavProps) {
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
    <header className="sticky top-0 z-30 h-12 shrink-0 border-b border-edge bg-surface/95 backdrop-blur">
      <div className="flex h-full w-full items-center justify-between gap-3 px-3 sm:px-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <button
            type="button"
            onClick={() => navigate("/ingest")}
            className="flex shrink-0 items-center gap-2 text-ink hover:opacity-85"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-brand-soft text-brand">
              <Sparkles size={15} />
            </span>
            <span className="text-sm font-bold tracking-tight">CodeSense</span>
          </button>
          {!centerSlot && (
            <span className="cs-badge hidden sm:inline">Multimodal Agentic RAG</span>
          )}
          {repoId && !centerSlot && (
            <span
              className="max-w-[12rem] truncate rounded-md bg-brand-soft px-2 py-0.5 font-mono text-xs text-brand"
              title={repoId}
            >
              {repoId}
            </span>
          )}
        </div>

        {centerSlot && (
          <div className="flex min-w-0 flex-1 items-center justify-center">{centerSlot}</div>
        )}

        <div className="flex shrink-0 items-center gap-1.5">
          {rightSlot}
          <ThemeToggle />
          <button
            type="button"
            onClick={() => navigate("/ingest")}
            className="cs-btn-ghost px-2.5 py-1 text-xs"
            title="Workspaces & New Repo"
          >
            <Plus size={13} />
            <span className="hidden md:inline">Workspaces</span>
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="cs-btn-ghost px-2.5 py-1 text-xs"
            title="Logout"
          >
            <LogOut size={13} />
            <span className="hidden md:inline">Logout</span>
          </button>
        </div>
      </div>
    </header>
  );
}
