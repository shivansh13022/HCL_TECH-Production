import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import type { AnalysisType, AnalyzeResponse } from "../types/api";

interface AnalyzePanelProps {
  token: string;
  repoId: string;
}

const ANALYSIS_TYPES: { value: AnalysisType; label: string }[] = [
  { value: "architecture_consistency", label: "Architecture-to-Code Consistency" },
  { value: "log_rca", label: "Log-Based Root Cause Analysis" },
  { value: "security", label: "Security Analysis" },
  { value: "impact_analysis", label: "Change Impact Analysis" },
  { value: "flow_explanation", label: "Feature / API Flow Explanation" },
];

export function AnalyzePanel({ token, repoId }: AnalyzePanelProps) {
  const [analysisType, setAnalysisType] = useState<AnalysisType>("security");
  const [target, setTarget] = useState("");
  const [logSnippet, setLogSnippet] = useState("");
  const [result, setResult] = useState<AnalyzeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleAnalyze(e: FormEvent) {
    e.preventDefault();
    if (!repoId.trim()) {
      setError("Ingest or enter a repo_id first.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const res = await apiClient.analyze(token, {
        repo_id: repoId,
        analysis_type: analysisType,
        target,
        log_snippet: logSnippet || undefined,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleAnalyze}
        className="space-y-3 rounded-xl border border-slate-800 bg-slate-900 p-5"
      >
        <div className="grid gap-3 md:grid-cols-2">
          <select
            value={analysisType}
            onChange={(e) => setAnalysisType(e.target.value as AnalysisType)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            {ANALYSIS_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
          <input
            required
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            placeholder="Target file, module, or symbol (e.g. app/auth)"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
        </div>
        <textarea
          rows={3}
          value={logSnippet}
          onChange={(e) => setLogSnippet(e.target.value)}
          placeholder="Optional log snippet or error trace..."
          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        />
        <button
          disabled={loading}
          type="submit"
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          {loading ? "Running..." : "Run Analysis"}
        </button>
      </form>

      {error && (
        <div className="rounded-lg border border-red-800 bg-red-950/60 px-4 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900 p-5 text-sm">
          <p className="text-slate-100">{result.summary}</p>
          {result.findings.map((f, idx) => (
            <div key={idx} className="rounded-lg border border-slate-800 bg-slate-950 p-3">
              <div className="font-semibold text-white">
                [{f.severity.toUpperCase()}] {f.title}
              </div>
              <p className="mt-1 text-xs text-slate-300">{f.description}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
