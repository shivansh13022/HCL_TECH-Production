import { useState } from "react";
import { apiClient } from "./api/client";
import { AnalyzePanel } from "./components/AnalyzePanel";
import { AuthPanel } from "./components/AuthPanel";
import { ChatPanel } from "./components/ChatPanel";
import { IngestPanel } from "./components/IngestPanel";
import { TestGenPanel } from "./components/TestGenPanel";

type Tab = "ingest" | "chat" | "analyze" | "tests";

export function App() {
  const [token, setToken] = useState<string | null>(null);
  const [username, setUsername] = useState<string>("");
  const [repoId, setRepoId] = useState<string>("");
  const [activeTab, setActiveTab] = useState<Tab>("ingest");

  async function handleLogout() {
    if (token) {
      await apiClient.logout(token).catch(() => undefined);
    }
    setToken(null);
    setUsername("");
  }

  if (!token) {
    return (
      <main className="min-h-screen px-4 py-8">
        <AuthPanel
          onAuthenticated={(tok, user) => {
            setToken(tok);
            setUsername(user);
          }}
        />
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/70">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-4 py-3">
          <div className="flex items-center gap-3">
            <span className="text-lg font-bold text-white">CodeSense</span>
            <span className="rounded bg-indigo-950 px-2 py-0.5 text-xs text-indigo-300">
              Multimodal Agentic RAG
            </span>
          </div>

          <div className="flex items-center gap-3">
            <input
              value={repoId}
              onChange={(e) => setRepoId(e.target.value)}
              placeholder="Active repo_id"
              className="w-40 rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
            />
            <span className="text-xs text-slate-400">@{username}</span>
            <button
              type="button"
              onClick={handleLogout}
              className="rounded border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
            >
              Logout
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6">
        <nav className="mb-6 flex gap-2 border-b border-slate-800 pb-3">
          {(
            [
              ["ingest", "1. Ingest Repo"],
              ["chat", "2. Agentic Chat"],
              ["analyze", "3. Analyze"],
              ["tests", "4. Generate Tests"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
                activeTab === id
                  ? "bg-indigo-600 text-white"
                  : "text-slate-400 hover:bg-slate-900 hover:text-white"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>

        {activeTab === "ingest" && (
          <IngestPanel token={token} repoId={repoId} onRepoSelected={setRepoId} />
        )}
        {activeTab === "chat" && <ChatPanel token={token} repoId={repoId} />}
        {activeTab === "analyze" && <AnalyzePanel token={token} repoId={repoId} />}
        {activeTab === "tests" && <TestGenPanel token={token} repoId={repoId} />}
      </main>
    </div>
  );
}

export default App;
