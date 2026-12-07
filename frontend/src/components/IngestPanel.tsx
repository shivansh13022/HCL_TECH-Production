import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import type { RepoStatusResponse } from "../types/api";

interface IngestPanelProps {
  token: string;
  repoId: string;
  onRepoSelected: (repoId: string) => void;
}

export function IngestPanel({ token, repoId, onRepoSelected }: IngestPanelProps) {
  const [githubUrl, setGithubUrl] = useState("https://github.com/actualbudget/actual");
  const [branch, setBranch] = useState("");
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [statusData, setStatusData] = useState<RepoStatusResponse | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleUrlSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiClient.ingestUrl(token, githubUrl, branch || undefined);
      onRepoSelected(res.repo_id);
      setMessage(res.message);
      const st = await apiClient.getRepoStatus(token, res.repo_id);
      setStatusData(st);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ingestion failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleZipSubmit(e: FormEvent) {
    e.preventDefault();
    if (!zipFile) return;
    setError(null);
    setLoading(true);
    try {
      const res = await apiClient.ingestZip(token, zipFile);
      onRepoSelected(res.repo_id);
      setMessage(res.message);
      const st = await apiClient.getRepoStatus(token, res.repo_id);
      setStatusData(st);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ZIP upload failed");
    } finally {
      setLoading(false);
    }
  }

  async function refreshStatus() {
    if (!repoId) return;
    setError(null);
    try {
      const st = await apiClient.getRepoStatus(token, repoId);
      setStatusData(st);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status lookup failed");
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-6 md:grid-cols-2">
        <form
          onSubmit={handleUrlSubmit}
          className="space-y-3 rounded-xl border border-slate-800 bg-slate-900 p-5"
        >
          <h2 className="text-sm font-semibold text-white">Ingest Public GitHub URL</h2>
          <input
            required
            value={githubUrl}
            onChange={(e) => setGithubUrl(e.target.value)}
            placeholder="https://github.com/owner/repo"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <input
            value={branch}
            onChange={(e) => setBranch(e.target.value)}
            placeholder="Branch (optional)"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <button
            disabled={loading}
            type="submit"
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            Ingest GitHub Repo
          </button>
        </form>

        <form
          onSubmit={handleZipSubmit}
          className="space-y-3 rounded-xl border border-slate-800 bg-slate-900 p-5"
        >
          <h2 className="text-sm font-semibold text-white">Upload Repository ZIP</h2>
          <input
            type="file"
            accept=".zip"
            onChange={(e) => setZipFile(e.target.files?.[0] ?? null)}
            className="block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-xs file:text-white"
          />
          <button
            disabled={loading || !zipFile}
            type="submit"
            className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            Upload & Ingest ZIP
          </button>
        </form>
      </div>

      {message && (
        <div className="rounded-lg border border-indigo-800 bg-indigo-950/50 px-4 py-2 text-xs text-indigo-200">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-800 bg-red-950/60 px-4 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      {statusData && (
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 text-sm">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-white">
              Repository Status: <span className="text-indigo-400">{statusData.repo_id}</span>
            </h3>
            <button
              type="button"
              onClick={refreshStatus}
              className="rounded border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
            >
              Refresh
            </button>
          </div>
          <div className="mt-3 grid gap-2 text-xs text-slate-300 sm:grid-cols-2">
            <div>Source: {statusData.source}</div>
            <div>Branch/Commit: {statusData.branch_or_commit}</div>
            <div>Status: {statusData.status}</div>
            <div>
              Processed: {statusData.files_processed} | Skipped: {statusData.files_skipped}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
