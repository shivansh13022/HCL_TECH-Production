import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import type { ChatResponse } from "../types/api";

interface ChatPanelProps {
  token: string;
  repoId: string;
}

export function ChatPanel({ token, repoId }: ChatPanelProps) {
  const [question, setQuestion] = useState("");
  const [response, setResponse] = useState<ChatResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    if (!repoId.trim()) {
      setError("Ingest or enter a repo_id first.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const res = await apiClient.chat(token, repoId, question);
      setResponse(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chat request failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={handleAsk} className="flex gap-2">
        <input
          required
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask an engineering question about the repository..."
          className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
        />
        <button
          disabled={loading}
          type="submit"
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          {loading ? "Thinking..." : "Ask"}
        </button>
      </form>

      {error && (
        <div className="rounded-lg border border-red-800 bg-red-950/60 px-4 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      {response && (
        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Confidence: {(response.confidence * 100).toFixed(0)}%</span>
            {response.insufficient_evidence && (
              <span className="rounded bg-amber-950 px-2 py-0.5 text-amber-300">
                Insufficient Evidence / Guarded
              </span>
            )}
          </div>
          <p className="whitespace-pre-wrap text-sm text-slate-100">{response.answer}</p>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
              Citations ({response.citations.length})
            </h3>
            <ul className="mt-2 space-y-2">
              {response.citations.map((c, idx) => (
                <li
                  key={`${c.file_path}-${idx}`}
                  className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs"
                >
                  <div className="font-mono text-indigo-300">
                    {c.file_path}
                    {c.start_line ? `:${c.start_line}-${c.end_line ?? c.start_line}` : ""} (
                    {c.modality})
                  </div>
                  {c.snippet && <pre className="mt-1 overflow-x-auto text-slate-400">{c.snippet}</pre>}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
              Agent Tool Trace ({response.tool_trace.length})
            </h3>
            <ul className="mt-2 space-y-1 text-xs text-slate-400">
              {response.tool_trace.map((t, idx) => (
                <li key={`${t.tool_name}-${idx}`}>
                  <span className="font-mono text-emerald-400">{t.tool_name}</span>: {t.input_summary}{" "}
                  → {t.output_summary}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
