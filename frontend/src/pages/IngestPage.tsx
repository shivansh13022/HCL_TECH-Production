import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Clock3, FileArchive, Link2, Loader2, MessageSquareOff, Search, Trash2, UploadCloud } from "lucide-react";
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

export function IngestPage() {
  const navigate = useNavigate();
  const [token] = useState(() => getStoredToken() ?? "");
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
        // Ignore offline/demo mode errors.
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

  function chatPreview(repoId: string) {
    const messages = getChatMessages(repoId);
    const reversed = [...messages].reverse();
    return {
      count: messages.length,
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
      <main className="mx-auto max-w-5xl px-4 py-10">
        <div className="mx-auto max-w-2xl text-center">
          <span className="cs-badge">Step 1 of 2</span>
          <h1 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
            Know About Your Codebase
          </h1>
          <p className="mt-3 text-sm text-muted">
            Ingest a public GitHub repository or upload a ZIP. CodeSense classifies artefacts and
            builds a grounded, searchable index.
          </p>
        </div>

        {savedRepos.length > 0 && (
          <section className="cs-card mt-8 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold">Existing Repositories & Recent Chats</h2>
                <p className="mt-1 text-xs text-muted">Saved workspaces for @{currentUser}</p>
              </div>
              <div className="flex items-center gap-2">
                {savedRepos.length > 2 && (
                  <div className="relative">
                    <Search size={13} className="absolute left-2.5 top-2.5 text-muted" />
                    <input
                      value={repoSearch}
                      onChange={(e) => setRepoSearch(e.target.value)}
                      placeholder="Filter workspaces..."
                      className="cs-input w-48 pl-8 py-1.5 text-xs"
                    />
                  </div>
                )}
                <span className="cs-badge">{filteredSavedRepos.length} repos</span>
              </div>
            </div>
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              {filteredSavedRepos.map((repo) => {
                const preview = chatPreview(repo.repoId);
                return (
                  <div key={repo.repoId} className="rounded-lg border border-edge bg-surface-alt p-4">
                    <div className="flex items-start justify-between gap-2">
                      <p className="min-w-0 flex-1 truncate font-mono text-xs text-ink" title={repo.source}>
                        {repo.source || "Unknown source"}
                      </p>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-xs ${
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
                    <p className="mt-1 truncate font-mono text-xs text-muted" title={repo.repoId}>
                      repo_id: {repo.repoId}
                    </p>
                    {repo.branchOrCommit && (
                      <p className="mt-1 truncate text-xs text-muted">Branch: {repo.branchOrCommit}</p>
                    )}
                    <p className="mt-3 flex items-center gap-1.5 text-xs text-muted">
                      <Clock3 size={12} /> {preview.count} saved chat messages
                    </p>
                    {preview.question && (
                      <p className="mt-2 truncate text-xs text-ink" title={preview.question}>
                        Q: {preview.question}
                      </p>
                    )}
                    {preview.answer && (
                      <p className="mt-1 line-clamp-2 text-xs text-muted" title={preview.answer}>
                        A: {preview.answer}
                      </p>
                    )}
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => navigate(`/workspace/${repo.repoId}`)}
                        className="cs-btn-ghost text-xs"
                      >
                        Open Workspace <ArrowRight size={13} />
                      </button>
                      {preview.count > 0 && (
                        <button
                          type="button"
                          onClick={() => handleClearRepoChat(repo.repoId)}
                          title="Clear saved chat messages"
                          className="cs-btn-ghost px-2.5 text-xs text-muted hover:text-amber-500"
                        >
                          <MessageSquareOff size={12} /> Clear Chat
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={deletingId === repo.repoId}
                        onClick={() => void handleDeleteRepo(repo.repoId, repo.source || repo.repoId)}
                        title="Delete workspace and index"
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

        <div className="mt-8 grid gap-5 md:grid-cols-2">
          <form onSubmit={handleUrlSubmit} className="cs-card space-y-4 p-5">
            <div className="flex items-center gap-2">
              <Link2 size={17} className="text-brand" />
              <h2 className="text-sm font-semibold">GitHub Repository Link</h2>
            </div>
            <input
              required
              value={githubUrl}
              onChange={(event) => setGithubUrl(event.target.value)}
              placeholder="https://github.com/owner/repo"
              className="cs-input"
            />
            <input
              value={branch}
              onChange={(event) => setBranch(event.target.value)}
              placeholder="Branch (optional)"
              className="cs-input"
            />
            <button type="submit" disabled={loading || !githubUrl.trim()} className="cs-btn w-full">
              {loading ? <Loader2 size={14} className="animate-spin" /> : <ArrowRight size={14} />}
              Analyze Repository
            </button>
          </form>

          <form onSubmit={handleZipSubmit} className="cs-card space-y-4 p-5">
            <div className="flex items-center gap-2">
              <FileArchive size={17} className="text-brand" />
              <h2 className="text-sm font-semibold">ZIP File Upload</h2>
            </div>
            <div
              onDragOver={(event) => {
                event.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
              className={`flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed p-6 text-center ${
                dragActive ? "border-brand bg-brand-soft" : "border-edge bg-surface-alt"
              }`}
            >
              <UploadCloud size={22} className="text-brand" />
              <p className="text-xs text-muted">Drag & drop a .zip here, or choose a file</p>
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
              Analyze Repository
            </button>
          </form>
        </div>

        {error && (
          <div className="mt-5 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-500">
            {error}
          </div>
        )}
        {message && <p className="mt-5 text-center text-sm text-brand">{message}</p>}

        {repoId && (
          <section className="cs-card mt-8 p-5">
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
                    Continue to Workspace <ArrowRight size={14} />
                  </button>
                )}
              </div>
            </div>

            <div className="mt-4">
              <div className="h-2.5 w-full overflow-hidden rounded-full bg-surface-alt">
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
              {statusData?.status === "failed" && (
                <span className="cs-pill border-red-500/40 text-red-500">failed</span>
              )}
            </div>

            {statusData && (
              <>
                <div className="mt-5 grid gap-3 text-xs text-muted sm:grid-cols-3">
                  <p>
                    Processed:{" "}
                    <span className="font-semibold text-ink">
                      {statusData.files_processed}
                      {statusData.total_files ? ` / ${statusData.total_files}` : ""}
                    </span>
                  </p>
                  <p>
                    Skipped: <span className="font-semibold text-ink">{statusData.files_skipped}</span>
                  </p>
                  <p>
                    Chunks: <span className="font-semibold text-ink">{statusData.chunk_count ?? 0}</span>
                  </p>
                  <p className="truncate sm:col-span-2" title={statusData.source}>
                    Source: {statusData.source}
                  </p>
                  <p className="truncate" title={statusData.branch_or_commit}>
                    Branch / commit: {statusData.branch_or_commit}
                  </p>
                </div>

                {statusData.unsupported_files.length > 0 && (
                  <div className="mt-4 rounded-lg bg-surface-alt p-3 text-xs text-muted">
                    <p className="font-semibold text-ink">Unsupported files</p>
                    <p className="mt-1 break-all">{statusData.unsupported_files.join(", ")}</p>
                  </div>
                )}
                {statusData.errors.length > 0 && (
                  <div className="mt-4 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-500">
                    <p className="font-semibold">Errors</p>
                    <ul className="mt-1 list-inside list-disc">
                      {statusData.errors.map((item, index) => (
                        <li key={index}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </>
            )}
          </section>
        )}

        <section className="cs-card mx-auto mt-8 flex max-w-2xl flex-col gap-3 p-5 sm:flex-row">
          <input
            value={existingId}
            onChange={(event) => setExistingId(event.target.value)}
            placeholder="Already have a repo_id?"
            className="cs-input flex-1"
          />
          <button
            type="button"
            disabled={!existingId.trim()}
            onClick={() => navigate(`/workspace/${existingId.trim()}`)}
            className="cs-btn-ghost"
          >
            Open Workspace <ArrowRight size={14} />
          </button>
        </section>
      </main>
    </div>
  );
}
