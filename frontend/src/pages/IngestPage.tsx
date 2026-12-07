import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Clock3,
  FileArchive,
  FolderGit2,
  Link2,
  Loader2,
  MessageSquareOff,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { apiClient, getStoredToken } from "../api/client";
import { getStoredUser } from "../lib/auth";
import {
  clearChatMessages,
  deleteSavedRepo,
  getChatMessages,
  listSavedRepos,
  saveRepo,
  updateRepoStatus,
  type SavedRepo,
} from "../lib/history";
import type { RepoStatus, RepoStatusResponse } from "../types/api";
import { TopNav } from "../components/TopNav";

const STEPS = ["queued", "cloning", "parsing", "indexing", "ready"] as const;

const EVAL_PRESETS = [
  {
    key: "fastapi_template",
    label: "FastAPI Template",
    url: "https://github.com/fastapi/full-stack-fastapi-template",
    branch: "master",
  },
  {
    key: "paperless_ngx",
    label: "Paperless-ngx",
    url: "https://github.com/paperless-ngx/paperless-ngx",
    branch: "dev",
  },
  {
    key: "actual_budget",
    label: "Actual Budget",
    url: "https://github.com/actualbudget/actual",
    branch: "master",
  },
  {
    key: "inventree",
    label: "InvenTree",
    url: "https://github.com/inventree/InvenTree",
    branch: "master",
  },
  {
    key: "snipe_it",
    label: "Snipe-IT",
    url: "https://github.com/grokability/snipe-it",
    branch: "master",
  },
  {
    key: "qdrant",
    label: "Qdrant",
    url: "https://github.com/qdrant/qdrant",
    branch: "master",
  },
];

export function IngestPage() {
  const navigate = useNavigate();
  const [token] = useState(() => getStoredToken() ?? "");
  const [ingestTab, setIngestTab] = useState<"github" | "zip">("github");
  const [githubUrl, setGithubUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [existingId, setExistingId] = useState("");
  const [repoId, setRepoId] = useState("");
  const [statusData, setStatusData] = useState<RepoStatusResponse | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [savedRepos, setSavedRepos] = useState<SavedRepo[]>(() => listSavedRepos());
  const [repoSearch, setRepoSearch] = useState("");
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const currentUser = getStoredUser() ?? "this user";

  function refreshSavedRepos() {
    setSavedRepos(listSavedRepos());
  }

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    apiClient
      .listRepos(token)
      .then((res) => {
        if (cancelled) return;
        for (const r of res.repos) {
          saveRepo({
            repoId: r.repo_id,
            source: r.source || `repo:${r.repo_id}`,
            branchOrCommit: r.branch_or_commit || "",
            status: r.status,
          });
        }
        refreshSavedRepos();
      })
      .catch(() => {
        // Ignore offline errors.
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  async function handleDeleteRepo(targetRepoId: string, label: string) {
    if (!window.confirm(`Delete workspace "${label}" (${targetRepoId}) and all its indexed data?`)) {
      return;
    }
    setDeletingId(targetRepoId);
    try {
      if (token) {
        await apiClient.deleteRepo(token, targetRepoId).catch(() => null);
      }
      deleteSavedRepo(targetRepoId);
      if (repoId === targetRepoId) {
        setRepoId("");
        setStatusData(null);
      }
      refreshSavedRepos();
    } finally {
      setDeletingId(null);
    }
  }

  function handleClearRepoChat(targetRepoId: string) {
    clearChatMessages(targetRepoId);
    refreshSavedRepos();
  }

  const filteredSavedRepos = savedRepos.filter((repo) => {
    const q = repoSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      repo.source.toLowerCase().includes(q) ||
      repo.repoId.toLowerCase().includes(q) ||
      repo.branchOrCommit.toLowerCase().includes(q)
    );
  });

  const done = statusData?.status === "ready" || statusData?.status === "failed";

  useEffect(() => {
    if (!repoId || done) return;
    let cancelled = false;

    async function refresh() {
      try {
        const next = await apiClient.getRepoStatus(token, repoId);
        if (!cancelled) {
          setStatusData(next);
          updateRepoStatus(repoId, next.status);
          if (next.status === "failed" && next.errors?.length) {
            setError(next.errors[next.errors.length - 1]);
          }
        }
      } catch (reason) {
        if (!cancelled) {
          setError(reason instanceof Error ? reason.message : "Status lookup failed");
        }
      }
    }

    void refresh();
    const timer = window.setInterval(refresh, 1000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [repoId, done, token]);

  useEffect(() => {
    if (statusData?.status === "ready" && repoId) {
      navigate(`/workspace/${repoId}`, { replace: true });
    }
  }, [statusData?.status, repoId, navigate]);

  async function startIngestion(
    action: () => Promise<{ repo_id: string; message: string; status: RepoStatus }>,
    source: string,
    branchOrCommit: string,
  ) {
    setError(null);
    setLoading(true);
    setStatusData(null);
    try {
      const result = await action();
      setRepoId(result.repo_id);
      setMessage(result.message);
      saveRepo({
        repoId: result.repo_id,
        source,
        branchOrCommit,
        status: result.status,
      });
      refreshSavedRepos();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Ingestion failed");
    } finally {
      setLoading(false);
    }
  }

  function handleUrlSubmit(event: FormEvent) {
    event.preventDefault();
    void startIngestion(
      () => apiClient.ingestUrl(token, githubUrl, branch || undefined),
      githubUrl.trim(),
      branch.trim(),
    );
  }

  function handleZipSubmit(event: FormEvent) {
    event.preventDefault();
    if (!zipFile) return;
    void startIngestion(
      () => apiClient.ingestZip(token, zipFile!),
      zipFile.name,
      "",
    );
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(false);
    const file = event.dataTransfer.files?.[0] ?? null;
    if (file && file.name.toLowerCase().endsWith(".zip")) setZipFile(file);
    else setError("Please drop a .zip archive.");
  }

  function chatPreview(id: string) {
    const msgs = getChatMessages(id);
    const reversed = [...msgs].reverse();
    return {
      count: msgs.length,
      question: reversed.find((item) => item.role === "user")?.text,
      answer: reversed.find((item) => item.role === "assistant")?.text,
    };
  }

  const currentStep = Math.max(
    0,
    statusData ? STEPS.indexOf(statusData.status as (typeof STEPS)[number]) : 0,
  );

  return (
    <div className="min-h-screen bg-app text-ink">
      <TopNav />
      <main className="mx-auto max-w-5xl px-4 py-8">
        <div className="mx-auto max-w-2xl text-center">
          <span className="cs-badge inline-flex items-center gap-1.5">
            <Sparkles size={11} /> Antigravity Codebase Workspace
          </span>
          <h1 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
            Understand Any Codebase Fast
          </h1>
          <p className="mt-2.5 text-sm text-muted">
            Clone a public GitHub repository or upload a ZIP. CodeSense indexes code, docs, AST
            dependencies, and diagrams in two fast phases so you can start chatting right away.
          </p>
        </div>

        {/* Tabbed Ingest Card */}
        <section className="cs-card mx-auto mt-8 max-w-3xl overflow-hidden">
          <div className="flex items-center justify-between border-b border-edge bg-surface-alt/50 px-4 py-2.5">
            <div className="flex gap-1.5">
              <button
                type="button"
                onClick={() => setIngestTab("github")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  ingestTab === "github"
                    ? "bg-brand-soft text-brand"
                    : "text-muted hover:bg-surface hover:text-ink"
                }`}
              >
                <Link2 size={13} /> GitHub Repository
              </button>
              <button
                type="button"
                onClick={() => setIngestTab("zip")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  ingestTab === "zip"
                    ? "bg-brand-soft text-brand"
                    : "text-muted hover:bg-surface hover:text-ink"
                }`}
              >
                <FileArchive size={13} /> Upload ZIP Archive
              </button>
            </div>
            <span className="hidden text-[11px] text-muted sm:inline">Two-phase fast indexing</span>
          </div>

          <div className="p-5">
            {ingestTab === "github" ? (
              <form onSubmit={handleUrlSubmit} className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-3">
                  <input
                    required
                    value={githubUrl}
                    onChange={(event) => setGithubUrl(event.target.value)}
                    placeholder="https://github.com/owner/repo"
                    className="cs-input sm:col-span-2"
                  />
                  <input
                    value={branch}
                    onChange={(event) => setBranch(event.target.value)}
                    placeholder="Branch (optional)"
                    className="cs-input"
                  />
                </div>

                <div>
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Eval Benchmark Presets
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {EVAL_PRESETS.map((preset) => (
                      <button
                        key={preset.key}
                        type="button"
                        onClick={() => {
                          setGithubUrl(preset.url);
                          setBranch(preset.branch);
                        }}
                        className="cs-pill cursor-pointer text-[11px]"
                      >
                        <FolderGit2 size={11} className="text-brand" />
                        {preset.label}
                      </button>
                    ))}
                  </div>
                </div>

                <button type="submit" disabled={loading || !githubUrl.trim()} className="cs-btn w-full">
                  {loading ? <Loader2 size={14} className="animate-spin" /> : <ArrowRight size={14} />}
                  Ingest & Open Workspace
                </button>
              </form>
            ) : (
              <form onSubmit={handleZipSubmit} className="space-y-4">
                <div
                  onDragOver={(event) => {
                    event.preventDefault();
                    setDragActive(true);
                  }}
                  onDragLeave={() => setDragActive(false)}
                  onDrop={handleDrop}
                  className={`flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed p-7 text-center transition ${
                    dragActive ? "border-brand bg-brand-soft" : "border-edge bg-surface-alt/50"
                  }`}
                >
                  <UploadCloud size={24} className="text-brand" />
                  <p className="text-xs text-muted">Drag & drop a .zip archive here, or browse</p>
                  <input
                    type="file"
                    accept=".zip"
                    onChange={(event) => setZipFile(event.target.files?.[0] ?? null)}
                    className="max-w-full text-xs text-muted"
                  />
                  {zipFile && <p className="truncate font-mono text-xs text-ink">{zipFile.name}</p>}
                </div>
                <button type="submit" disabled={loading || !zipFile} className="cs-btn w-full">
                  {loading ? <Loader2 size={14} className="animate-spin" /> : <UploadCloud size={14} />}
                  Extract & Open Workspace
                </button>
              </form>
            )}
          </div>
        </section>

        {error && (
          <div className="mx-auto mt-5 max-w-3xl rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-500">
            {error}
          </div>
        )}
        {message && <p className="mt-4 text-center text-xs text-brand">{message}</p>}

        {repoId && (
          <section className="cs-card mx-auto mt-6 max-w-3xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="flex items-center gap-2 text-sm font-semibold">
                  {statusData?.status !== "ready" && statusData?.status !== "failed" && (
                    <Loader2 size={14} className="animate-spin text-brand" />
                  )}
                  {statusData?.status === "ready"
                    ? "Repository Ready"
                    : statusData?.status === "failed"
                      ? "Indexing Failed"
                      : "Indexing Repository..."}
                </h2>
                <p className="mt-1 font-mono text-xs text-muted">repo_id: {repoId}</p>
              </div>
              <div className="flex items-center gap-3">
                <span className="font-mono text-sm font-semibold text-brand">
                  {statusData?.progress_percent ?? 5}%
                </span>
                {statusData?.status === "ready" && (
                  <button
                    type="button"
                    onClick={() => navigate(`/workspace/${repoId}`)}
                    className="cs-btn"
                  >
                    Open Workspace <ArrowRight size={14} />
                  </button>
                )}
              </div>
            </div>

            <div className="mt-4">
              <div className="h-2 w-full overflow-hidden rounded-full bg-surface-alt">
                <div
                  className={`h-full transition-all duration-300 ${
                    statusData?.status === "failed" ? "bg-red-500" : "bg-brand"
                  }`}
                  style={{ width: `${Math.max(4, statusData?.progress_percent ?? 5)}%` }}
                />
              </div>
              <p className="mt-2 truncate text-xs text-muted">
                {statusData?.current_stage || "Starting ingestion pipeline..."}
              </p>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              {STEPS.map((step, index) => {
                const active = statusData?.status === step;
                const complete = index < currentStep;
                return (
                  <span
                    key={step}
                    className={`cs-pill flex items-center gap-1 ${
                      active ? "border-brand bg-brand-soft text-brand" : complete ? "text-ink" : ""
                    }`}
                  >
                    {active && step !== "ready" && <Loader2 size={11} className="animate-spin" />}
                    {complete ? "✓" : index + 1}. {step}
                  </span>
                );
              })}
            </div>

            {statusData && (
              <div className="mt-4 grid gap-2 text-xs text-muted sm:grid-cols-3">
                <p>
                  Processed:{" "}
                  <strong className="text-ink">
                    {statusData.files_processed}
                    {statusData.total_files ? ` / ${statusData.total_files}` : ""}
                  </strong>
                </p>
                <p>
                  Skipped: <strong className="text-ink">{statusData.files_skipped}</strong>
                </p>
                <p>
                  Chunks: <strong className="text-ink">{statusData.chunk_count ?? 0}</strong>
                </p>
              </div>
            )}
          </section>
        )}

        {/* Workspaces Management Grid */}
        {savedRepos.length > 0 && (
          <section className="cs-card mt-8 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold">Workspaces</h2>
                <p className="mt-0.5 text-xs text-muted">Saved repositories & chats for @{currentUser}</p>
              </div>
              <div className="flex items-center gap-2">
                {savedRepos.length > 2 && (
                  <div className="relative">
                    <Search size={13} className="absolute left-2.5 top-2.5 text-muted" />
                    <input
                      value={repoSearch}
                      onChange={(e) => setRepoSearch(e.target.value)}
                      placeholder="Filter workspaces..."
                      className="cs-input w-48 py-1.5 pl-8 text-xs"
                    />
                  </div>
                )}
                <span className="cs-badge">{filteredSavedRepos.length}</span>
              </div>
            </div>
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              {filteredSavedRepos.map((repo) => {
                const preview = chatPreview(repo.repoId);
                return (
                  <div key={repo.repoId} className="rounded-xl border border-edge bg-surface-alt/60 p-4">
                    <div className="flex items-start justify-between gap-2">
                      <p className="min-w-0 flex-1 truncate font-mono text-xs font-semibold text-ink" title={repo.source}>
                        {repo.source || "Unknown source"}
                      </p>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] ${
                          repo.status === "ready"
                            ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-500"
                            : repo.status === "failed"
                              ? "border-red-500/40 bg-red-500/10 text-red-500"
                              : "border-brand bg-brand-soft text-brand"
                        }`}
                      >
                        {repo.status}
                      </span>
                    </div>
                    <p className="mt-1 truncate font-mono text-[11px] text-muted" title={repo.repoId}>
                      {repo.repoId}
                      {repo.branchOrCommit ? ` · ${repo.branchOrCommit}` : ""}
                    </p>
                    <p className="mt-2.5 flex items-center gap-1.5 text-xs text-muted">
                      <Clock3 size={12} /> {preview.count} chat message(s)
                    </p>
                    {preview.question && (
                      <p className="mt-1.5 truncate text-xs text-ink" title={preview.question}>
                        Q: {preview.question}
                      </p>
                    )}
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => navigate(`/workspace/${repo.repoId}`)}
                        className="cs-btn-ghost text-xs"
                      >
                        Open <ArrowRight size={12} />
                      </button>
                      {preview.count > 0 && (
                        <button
                          type="button"
                          onClick={() => handleClearRepoChat(repo.repoId)}
                          className="cs-btn-ghost px-2.5 text-xs text-muted hover:text-amber-500"
                        >
                          <MessageSquareOff size={12} /> Clear Chat
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={deletingId === repo.repoId}
                        onClick={() => void handleDeleteRepo(repo.repoId, repo.source || repo.repoId)}
                        className="cs-btn-ghost ml-auto px-2.5 text-xs text-muted hover:border-red-500/40 hover:text-red-500"
                      >
                        {deletingId === repo.repoId ? (
                          <Loader2 size={12} className="animate-spin" />
                        ) : (
                          <Trash2 size={12} />
                        )}
                        Delete
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        <section className="cs-card mx-auto mt-6 flex max-w-3xl flex-col gap-3 p-4 sm:flex-row">
          <input
            value={existingId}
            onChange={(event) => setExistingId(event.target.value)}
            placeholder="Jump directly to a repo_id..."
            className="cs-input flex-1 text-xs"
          />
          <button
            type="button"
            disabled={!existingId.trim()}
            onClick={() => navigate(`/workspace/${existingId.trim()}`)}
            className="cs-btn-ghost text-xs"
          >
            Open Workspace <ArrowRight size={13} />
          </button>
        </section>
      </main>
    </div>
  );
}
