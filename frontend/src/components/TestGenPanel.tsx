import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import type { GenerateTestsResponse } from "../types/api";

interface TestGenPanelProps {
  token: string;
  repoId: string;
}

export function TestGenPanel({ token, repoId }: TestGenPanelProps) {
  const [targetPath, setTargetPath] = useState("");
  const [symbolName, setSymbolName] = useState("");
  const [framework, setFramework] = useState("pytest");
  const [result, setResult] = useState<GenerateTestsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleGenerate(e: FormEvent) {
    e.preventDefault();
    if (!repoId.trim()) {
      setError("Ingest or enter a repo_id first.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const res = await apiClient.generateTests(token, {
        repo_id: repoId,
        target_path: targetPath,
        symbol_name: symbolName || undefined,
        framework,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Test generation failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleGenerate}
        className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900 p-5 md:grid-cols-4"
      >
        <input
          required
          value={targetPath}
          onChange={(e) => setTargetPath(e.target.value)}
          placeholder="Target file path"
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white md:col-span-2"
        />
        <input
          value={symbolName}
          onChange={(e) => setSymbolName(e.target.value)}
          placeholder="Symbol (optional)"
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        />
        <div className="flex gap-2">
          <select
            value={framework}
            onChange={(e) => setFramework(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            <option value="pytest">pytest</option>
            <option value="vitest">vitest</option>
            <option value="jest">jest</option>
          </select>
          <button
            disabled={loading}
            type="submit"
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            Generate
          </button>
        </div>
      </form>

      {error && (
        <div className="rounded-lg border border-red-800 bg-red-950/60 px-4 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900 p-5">
          <div className="rounded-lg border border-amber-800 bg-amber-950/40 px-3 py-2 text-xs text-amber-200">
            {result.review_notice}
          </div>
          <p className="text-sm text-slate-200">{result.explanation}</p>
          <pre className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950 p-4 text-xs text-emerald-300">
            {result.test_code}
          </pre>
        </div>
      )}
    </div>
  );
}
