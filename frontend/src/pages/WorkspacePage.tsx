import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useParams } from "react-router-dom";
import {
  AlertTriangle,
  FileImage,
  FlaskConical,
  GitBranch,
  Link2,
  Loader2,
  MessageSquare,
  Network,
  PanelRightClose,
  PanelRightOpen,
  Paperclip,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  X,
  ZoomIn,
} from "lucide-react";
import { apiClient, getStoredToken } from "../api/client";
import { useTheme } from "../context/ThemeContext";
import { ARTEFACT_CATEGORIES, countsFromStatus } from "../lib/artefacts";
import {
  appendChatMessage,
  createMessageId,
  getChatMessages,
  type SavedChatMessage,
} from "../lib/history";
import { CodeBlock } from "../components/CodeBlock";
import { CodePreviewModal, type PreviewTarget } from "../components/CodePreviewModal";
import { CodeTreePanel } from "../components/CodeTreePanel";
import { MermaidDiagram, type DiagramMode } from "../components/MermaidDiagram";
import { TopNav } from "../components/TopNav";
import type {
  AnalysisType,
  AnalyzeResponse,
  ChatResponse,
  Citation,
  Finding,
  GenerateTestsResponse,
  RepoFileEntry,
  RepoGraphResponse,
  RepoStatusResponse,
  ToolTrace,
} from "../types/api";

type InsightTab = "diagram" | "diagrams" | "errors" | "retrieval" | "tests";

type ChatMessage = SavedChatMessage;

const ANALYSIS_OPTIONS: { id: AnalysisType; label: string }[] = [
  { id: "architecture_consistency", label: "Architecture" },
  { id: "security", label: "Security" },
  { id: "log_rca", label: "Log RCA" },
  { id: "impact_analysis", label: "Impact" },
  { id: "flow_explanation", label: "Flow Trace" },
];

const RETRIEVAL_BADGES = [
  "Hybrid Vector + BM25",
  "AST Dependency Graph",
  "VLM Multimodal Inspection",
  "Line Reader",
];

function severityOf(value: string): "High" | "Medium" | "Low" {
  const lower = value.toLowerCase();
  if (lower.includes("critical") || lower.includes("high")) return "High";
  if (lower.includes("med") || lower.includes("warn")) return "Medium";
  return "Low";
}

function severityClass(level: "High" | "Medium" | "Low"): string {
  if (level === "High") return "border-red-500/40 bg-red-500/10 text-red-500";
  if (level === "Medium") return "border-amber-500/40 bg-amber-500/10 text-amber-500";
  return "border-emerald-500/40 bg-emerald-500/10 text-emerald-500";
}

function languageForFramework(framework: string, targetPath: string): string {
  if (framework === "vitest" || framework === "jest") return "typescript";
  const ext = targetPath.slice(targetPath.lastIndexOf(".") + 1).toLowerCase();
  if (ext === "ts" || ext === "tsx") return "typescript";
  if (ext === "js" || ext === "jsx") return "javascript";
  return "python";
}

export function WorkspacePage() {
  const { repoId = "" } = useParams<{ repoId: string }>();
  const { theme } = useTheme();
  const [token] = useState(() => getStoredToken() ?? "");

  const [statusData, setStatusData] = useState<RepoStatusResponse | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [repoFiles, setRepoFiles] = useState<RepoFileEntry[]>([]);
  const [repoGraph, setRepoGraph] = useState<RepoGraphResponse | null>(null);
  const [citations, setCitations] = useState<Citation[]>([]);
  const [traces, setTraces] = useState<ToolTrace[]>([]);
  const [activeCategory, setActiveCategory] = useState<string | null>(null);
  const [insightTab, setInsightTab] = useState<InsightTab>("diagram");
  const [diagramMode, setDiagramMode] = useState<DiagramMode>("dependency");
  const [findings, setFindings] = useState<Finding[]>([]);
  const [analysisType, setAnalysisType] = useState<AnalysisType>("architecture_consistency");
  const [analysisTarget, setAnalysisTarget] = useState(".");
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [testTarget, setTestTarget] = useState("");
  const [testSymbol, setTestSymbol] = useState("");
  const [testFramework, setTestFramework] = useState("pytest");
  const [testResult, setTestResult] = useState<GenerateTestsResponse | null>(null);
  const [testError, setTestError] = useState<string | null>(null);
  const [testLoading, setTestLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>(() => getChatMessages(repoId));
  const [isTreeOpen, setIsTreeOpen] = useState(true);
  const [question, setQuestion] = useState("");
  const [pinned, setPinned] = useState<string[]>([]);
  const [attachment, setAttachment] = useState<File | null>(null);
  const [chatLoading, setChatLoading] = useState(false);
  const [preview, setPreview] = useState<PreviewTarget | null>(null);
  const [zoomed, setZoomed] = useState<Citation | null>(null);

  const questionRef = useRef<HTMLInputElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const threadRef = useRef<HTMLDivElement>(null);

  const absorb = useCallback((payload: {
    citations?: Citation[];
    tool_trace?: ToolTrace[];
  }) => {
    setCitations((current) => {
      const map = new Map(current.map((item) => [item.file_path, item]));
      for (const item of payload.citations ?? []) map.set(item.file_path, item);
      return Array.from(map.values());
    });
    setTraces((current) => {
      const map = new Map(current.map((item) => [item.tool_name, item]));
      for (const item of payload.tool_trace ?? []) map.set(item.tool_name, item);
      return Array.from(map.values());
    });
  }, []);

  const loadRepoAssets = useCallback(async () => {
    if (!token || !repoId) return;
    try {
      const [filesRes, graphRes] = await Promise.all([
        apiClient.getRepoFiles(token, repoId),
        apiClient.getRepoGraph(token, repoId).catch(() => null),
      ]);
      setRepoFiles(filesRes.files);
      if (graphRes) setRepoGraph(graphRes);
    } catch {
      // Files may not exist yet while cloning/extracting.
    }
  }, [repoId, token]);

  const runAnalysis = useCallback(
    async (type: AnalysisType, targetOverride?: string) => {
      if (!token || !repoId) return;
      setAnalysisLoading(true);
      setAnalysisError(null);
      setAnalysisType(type);
      const effectiveTarget = (targetOverride ?? analysisTarget).trim() || ".";
      try {
        const result: AnalyzeResponse = await apiClient.analyze(token, {
          repo_id: repoId,
          analysis_type: type,
          target: effectiveTarget,
        });
        setFindings(result.findings);
        absorb(result);
      } catch (reason) {
        setFindings([]);
        setAnalysisError(reason instanceof Error ? reason.message : "Analysis failed");
      } finally {
        setAnalysisLoading(false);
      }
    },
    [absorb, analysisTarget, repoId, token],
  );

  // Poll repo status until ready or failed
  useEffect(() => {
    if (!token || !repoId) return;
    let cancelled = false;
    let timer: number | undefined;

    async function poll() {
      try {
        const result = await apiClient.getRepoStatus(token, repoId);
        if (cancelled) return;
        setStatusData(result);
        setStatusError(null);
        if (result.status === "ready") {
          void loadRepoAssets();
          if (timer) window.clearInterval(timer);
        } else if (result.status === "failed") {
          if (timer) window.clearInterval(timer);
        }
      } catch (reason) {
        if (!cancelled) {
          setStatusError(reason instanceof Error ? reason.message : "Status lookup failed");
          void loadRepoAssets();
          if (timer) window.clearInterval(timer);
        }
      }
    }

    void poll();
    timer = window.setInterval(() => {
      void poll();
    }, 1500);

    return () => {
      cancelled = true;
      if (timer) window.clearInterval(timer);
    };
  }, [repoId, token, loadRepoAssets]);

  const paths = useMemo(() => {
    const fromRepo = repoFiles.map((item) => item.path);
    const fromCitations = citations.map((item) => item.file_path);
    return Array.from(new Set([...fromRepo, ...fromCitations])).filter(Boolean);
  }, [repoFiles, citations]);

  const counts = useMemo(() => countsFromStatus(statusData, paths), [statusData, paths]);

  const imageAssets = useMemo(() => {
    const map = new Map<string, Citation>();
    for (const file of repoFiles) {
      if (file.category === "image" || /\.(png|jpe?g|svg|webp)$/i.test(file.path)) {
        map.set(file.path, {
          file_path: file.path,
          modality: "image",
          snippet: "",
          page_or_asset: file.path,
        });
      }
    }
    for (const item of citations) {
      if (item.modality.toLowerCase().includes("image")) {
        map.set(item.file_path, item);
      }
    }
    return Array.from(map.values());
  }, [repoFiles, citations]);

  const codePaths = useMemo(
    () => repoFiles.filter((f) => f.category === "code").map((f) => f.path),
    [repoFiles],
  );

  useEffect(() => {
    if (!testTarget && codePaths[0]) {
      setTestTarget(codePaths[0]);
    } else if (!testTarget && paths[0]) {
      setTestTarget(paths[0]);
    }
  }, [codePaths, paths, testTarget]);

  useEffect(() => {
    setMessages(getChatMessages(repoId));
  }, [repoId]);

  useEffect(() => {
    if (threadRef.current) {
      threadRef.current.scrollTop = threadRef.current.scrollHeight;
    }
  }, [messages, chatLoading]);

  function citationLabel(item: Citation): string {
    if (item.start_line == null) return item.file_path;
    return `${item.file_path}:${item.start_line}-${item.end_line ?? item.start_line}`;
  }

  async function openPreview(path: string, lines?: string, fallbackSnippet?: string) {
    setPreview({
      path,
      lines,
      snippet: fallbackSnippet,
      loading: true,
      error: null,
    });
    if (!token || !repoId) {
      setPreview({ path, lines, snippet: fallbackSnippet, loading: false });
      return;
    }
    try {
      const fileData = await apiClient.getRepoFile(token, repoId, path);
      setPreview({
        path: fileData.path,
        snippet: fileData.content,
        lines: lines ?? `1-${fileData.total_lines}`,
        loading: false,
        truncated: fileData.truncated,
        language: fileData.language,
      });
    } catch (reason) {
      if (fallbackSnippet) {
        setPreview({ path, lines, snippet: fallbackSnippet, loading: false });
      } else {
        setPreview({
          path,
          lines,
          loading: false,
          error: reason instanceof Error ? reason.message : "Failed to load file content",
        });
      }
    }
  }

  function pinFromTree(path: string) {
    setPinned((current) => (current.includes(path) ? current : [...current, path]));
    setQuestion(`Explain the role and dependencies of ${path}`);
    questionRef.current?.focus();
  }

  function makeMessage(
    role: ChatMessage["role"],
    text: string,
    response?: ChatResponse,
  ): ChatMessage {
    return {
      id: createMessageId(role),
      role,
      text,
      response,
      createdAt: new Date().toISOString(),
    };
  }

  async function handleAsk(event?: FormEvent) {
    event?.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || !token || !repoId || chatLoading) return;

    const userMessage = makeMessage("user", trimmed);
    setMessages((current) => [...current, userMessage]);
    appendChatMessage(repoId, userMessage);
    setQuestion("");
    setChatLoading(true);
    try {
      const options =
        attachment || pinned.length
          ? { attachment: attachment ?? undefined, context_paths: pinned }
          : undefined;
      const result = await apiClient.chat(token, repoId, trimmed, options);
      absorb(result);
      const assistantMessage = makeMessage("assistant", result.answer, result);
      setMessages((current) => [...current, assistantMessage]);
      appendChatMessage(repoId, assistantMessage);
      setAttachment(null);
    } catch (reason) {
      const errorMessage = makeMessage(
        "error",
        reason instanceof Error ? reason.message : "Chat request failed",
      );
      setMessages((current) => [...current, errorMessage]);
      appendChatMessage(repoId, errorMessage);
    } finally {
      setChatLoading(false);
    }
  }

  async function handleGenerateTests(event: FormEvent) {
    event.preventDefault();
    if (!token || !repoId || !testTarget.trim()) return;
    setTestLoading(true);
    setTestError(null);
    try {
      const result = await apiClient.generateTests(token, {
        repo_id: repoId,
        target_path: testTarget.trim(),
        symbol_name: testSymbol.trim() || undefined,
        framework: testFramework,
      });
      setTestResult(result);
      absorb(result);
    } catch (reason) {
      setTestError(reason instanceof Error ? reason.message : "Test generation failed");
    } finally {
      setTestLoading(false);
    }
  }

  const isIndexing =
    statusData !== null && statusData.status !== "ready" && statusData.status !== "failed";

  const insightTabs: { id: InsightTab; label: string; icon: ReactNode }[] = [
    { id: "diagram", label: "Module Relations", icon: <Network size={14} /> },
    { id: "diagrams", label: "Relevant Diagrams", icon: <FileImage size={14} /> },
    { id: "errors", label: "Possible Errors", icon: <AlertTriangle size={14} /> },
    { id: "retrieval", label: "Retrieval Approaches", icon: <GitBranch size={14} /> },
    { id: "tests", label: "Generate Unit Tests", icon: <FlaskConical size={14} /> },
  ];

  return (
    <div className="flex min-h-screen flex-col bg-app text-ink">
      <TopNav repoId={repoId} />

      <main className="w-full flex-1 px-4 py-4">
        <div className="flex w-full items-start gap-4">
          <div className="flex w-full min-w-0 flex-1 flex-col gap-4">
            {statusData && (
              <section className="cs-card p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate font-mono text-sm font-semibold text-ink">
                        {statusData.source || `Repository ${repoId}`}
                      </span>
                      {statusData.branch_or_commit && (
                        <span className="cs-badge font-mono">{statusData.branch_or_commit}</span>
                      )}
                      <span
                        className={`rounded-full border px-2 py-0.5 text-xs ${
                          statusData.status === "ready"
                            ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-500"
                            : statusData.status === "failed"
                              ? "border-red-500/40 bg-red-500/10 text-red-500"
                              : "border-brand bg-brand-soft text-brand"
                        }`}
                      >
                        {statusData.status}
                      </span>
                    </div>
                    {isIndexing && (
                      <p className="mt-1 text-xs text-muted">
                        {statusData.current_stage || "Indexing repository..."}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-3 text-xs text-muted">
                    <span>
                      Files:{" "}
                      <strong className="text-ink">
                        {statusData.files_processed}
                        {statusData.total_files ? ` / ${statusData.total_files}` : ""}
                      </strong>
                    </span>
                    <span>
                      Chunks: <strong className="text-ink">{statusData.chunk_count ?? 0}</strong>
                    </span>
                  </div>
                </div>

                {isIndexing && (
                  <div className="mt-3">
                    <div className="flex items-center justify-between text-xs text-muted">
                      <span className="flex items-center gap-1.5">
                        <Loader2 size={12} className="animate-spin text-brand" />
                        Indexing progress
                      </span>
                      <span className="font-mono font-semibold text-brand">
                        {statusData.progress_percent ?? 10}%
                      </span>
                    </div>
                    <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-surface-alt">
                      <div
                        className="h-full bg-brand transition-all duration-300"
                        style={{ width: `${Math.max(4, statusData.progress_percent ?? 10)}%` }}
                      />
                    </div>
                  </div>
                )}

                {statusData.status === "failed" && statusData.errors.length > 0 && (
                  <p className="mt-2 text-xs text-red-500">{statusData.errors[0]}</p>
                )}
              </section>
            )}

            <section className="cs-card p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-sm font-semibold">Classified Files</h2>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setIsTreeOpen((open) => !open)}
                    className="cs-btn-ghost text-xs"
                  >
                    {isTreeOpen ? <PanelRightClose size={14} /> : <PanelRightOpen size={14} />}
                    {isTreeOpen ? "Hide Code Structure" : "Show Code Structure"}
                  </button>
                  <span className="cs-badge">{paths.length} indexed paths</span>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setActiveCategory(null)}
                  className={`cs-pill ${activeCategory === null ? "border-brand bg-brand-soft text-brand" : ""}`}
                >
                  All
                </button>
                {ARTEFACT_CATEGORIES.map((category) => (
                  <button
                    key={category.id}
                    type="button"
                    onClick={() => setActiveCategory(category.id)}
                    className={`cs-pill ${
                      activeCategory === category.id ? "border-brand bg-brand-soft text-brand" : ""
                    }`}
                    title={category.label}
                  >
                    {category.short} <span className="font-semibold">{counts[category.id] ?? 0}</span>
                  </button>
                ))}
              </div>
              {statusError && <p className="mt-3 text-xs text-red-500">{statusError}</p>}
            </section>

            <section className="cs-card flex min-h-[22rem] flex-col p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-sm font-semibold">Intelligence Deck</h2>
                <span className="flex items-center gap-1.5 text-xs text-muted">
                  <Sparkles size={13} className="text-brand" /> Grounded insights
                </span>
              </div>

              <div className="mt-3 flex flex-wrap gap-2">
                {insightTabs.map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setInsightTab(tab.id)}
                    className={`cs-btn-ghost text-xs ${
                      insightTab === tab.id ? "border-brand bg-brand-soft text-brand" : ""
                    }`}
                  >
                    {tab.icon}
                    {tab.label}
                  </button>
                ))}
              </div>

              <div className="mt-4 min-h-0 flex-1 overflow-auto rounded-lg border border-edge bg-surface-alt p-4">
                {insightTab === "diagram" && (
                  <div>
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs text-muted">
                        Derived from dependency graph & indexed paths.
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {(
                          [
                            ["dependency", "Module Graph"],
                            ["tree", "Directory Tree"],
                            ["flow", "RAG Pipeline"],
                          ] as const
                        ).map(([modeId, label]) => (
                          <button
                            key={modeId}
                            type="button"
                            onClick={() => setDiagramMode(modeId)}
                            className={`cs-pill text-xs ${
                              diagramMode === modeId ? "border-brand bg-brand-soft text-brand" : ""
                            }`}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <MermaidDiagram paths={paths} graph={repoGraph} mode={diagramMode} theme={theme} />
                  </div>
                )}

                {insightTab === "diagrams" && (
                  <div>
                    <p className="mb-3 text-xs text-muted">
                      Visual artefacts in this repository ({imageAssets.length}).
                    </p>
                    {imageAssets.length === 0 ? (
                      <div className="rounded-lg border border-dashed border-edge p-8 text-center text-xs text-muted">
                        No image files or diagram citations found in this repository.
                      </div>
                    ) : (
                      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                        {imageAssets.map((item) => (
                          <button
                            key={item.file_path}
                            type="button"
                            onClick={() => setZoomed(item)}
                            className="flex items-center gap-2 rounded-lg border border-edge bg-surface p-3 text-left hover:border-brand"
                          >
                            <FileImage size={16} className="shrink-0 text-brand" />
                            <span className="min-w-0 flex-1 truncate font-mono text-xs text-ink">
                              {item.page_or_asset || item.file_path}
                            </span>
                            <ZoomIn size={14} className="text-muted" />
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {insightTab === "errors" && (
                  <div>
                    <div className="mb-3 flex flex-wrap items-center gap-2">
                      {ANALYSIS_OPTIONS.map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => void runAnalysis(opt.id)}
                          disabled={analysisLoading}
                          className={`cs-pill ${
                            analysisType === opt.id ? "border-brand bg-brand-soft text-brand" : ""
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                      <input
                        value={analysisTarget}
                        onChange={(event) => setAnalysisTarget(event.target.value)}
                        placeholder="Target path (default .)"
                        className="cs-input max-w-[12rem] text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => void runAnalysis(analysisType)}
                        disabled={analysisLoading}
                        className="cs-btn-ghost text-xs"
                      >
                        {analysisLoading ? "Analyzing..." : "Run analysis"}
                      </button>
                    </div>
                    {analysisError && <p className="mb-3 text-xs text-red-500">{analysisError}</p>}
                    {findings.length === 0 ? (
                      <p className="text-xs text-muted">
                        Select an analysis mode and click &ldquo;Run analysis&rdquo; to inspect this repository.
                      </p>
                    ) : (
                      <ul className="space-y-2">
                        {findings.map((finding, index) => (
                          <li key={index} className="rounded-lg border border-edge bg-surface p-3">
                            <div className="flex flex-wrap items-center gap-2">
                              <span
                                className={`rounded-full border px-2 py-0.5 text-xs ${severityClass(severityOf(finding.severity))}`}
                              >
                                {severityOf(finding.severity)}
                              </span>
                              <span className="text-sm font-medium text-ink">{finding.title}</span>
                            </div>
                            <p className="mt-1 whitespace-pre-wrap text-xs text-muted">{finding.description}</p>
                            <div className="mt-2 flex flex-wrap gap-2">
                              {finding.citations.map((item) => (
                                <button
                                  key={`${item.file_path}-${item.start_line ?? 0}`}
                                  type="button"
                                  onClick={() =>
                                    void openPreview(
                                      item.file_path,
                                      item.start_line != null
                                        ? `${item.start_line}-${item.end_line ?? item.start_line}`
                                        : undefined,
                                      item.snippet,
                                    )
                                  }
                                  className="cs-badge font-mono"
                                >
                                  {citationLabel(item)}
                                </button>
                              ))}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}

                {insightTab === "retrieval" && (
                  <div>
                    <p className="mb-3 text-xs text-muted">
                      Retrieval signals observed in this session.
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {RETRIEVAL_BADGES.map((badge) => (
                        <span key={badge} className="cs-badge">
                          <ShieldCheck size={11} className="mr-1 inline" />
                          {badge}
                        </span>
                      ))}
                    </div>
                    {traces.length === 0 ? (
                      <p className="mt-4 text-xs text-muted">No tool traces captured yet.</p>
                    ) : (
                      <ul className="mt-4 space-y-2">
                        {traces.map((trace) => (
                          <li
                            key={trace.tool_name}
                            className="rounded-lg border border-edge bg-surface p-3 text-xs"
                          >
                            <p className="font-mono text-brand">{trace.tool_name}</p>
                            <p className="mt-1 text-muted">{trace.input_summary}</p>
                            <p className="mt-1 text-muted">→ {trace.output_summary}</p>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}

                {insightTab === "tests" && (
                  <div>
                    <form onSubmit={handleGenerateTests} className="flex flex-wrap gap-2">
                      <input
                        list="repo-code-files"
                        value={testTarget}
                        onChange={(event) => setTestTarget(event.target.value)}
                        placeholder="target_path (e.g. src/main.py)"
                        className="cs-input max-w-xs flex-1"
                      />
                      <datalist id="repo-code-files">
                        {codePaths.slice(0, 100).map((p) => (
                          <option key={p} value={p} />
                        ))}
                      </datalist>
                      <input
                        value={testSymbol}
                        onChange={(event) => setTestSymbol(event.target.value)}
                        placeholder="symbol (optional)"
                        className="cs-input max-w-[12rem] flex-1"
                      />
                      <select
                        value={testFramework}
                        onChange={(event) => setTestFramework(event.target.value)}
                        className="cs-input w-28"
                      >
                        <option value="pytest">pytest</option>
                        <option value="vitest">vitest</option>
                        <option value="jest">jest</option>
                      </select>
                      <button type="submit" disabled={testLoading || !testTarget.trim()} className="cs-btn">
                        {testLoading ? "Generating..." : "Generate"}
                      </button>
                    </form>
                    {testError && <p className="mt-3 text-xs text-red-500">{testError}</p>}
                    {testResult && (
                      <div className="mt-4 space-y-3">
                        <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-500">
                          {testResult.review_notice}
                        </p>
                        <p className="text-xs text-muted">{testResult.explanation}</p>
                        <CodeBlock
                          code={testResult.test_code}
                          language={languageForFramework(testResult.framework, testResult.target_path)}
                        />
                      </div>
                    )}
                  </div>
                )}
              </div>
            </section>

            <section className="cs-card flex h-[34rem] flex-col p-4">
              <div className="flex shrink-0 items-center justify-between border-b border-edge pb-3">
                <h2 className="text-sm font-semibold">Grounded Q&A</h2>
                <span className="cs-badge">{messages.length} turns</span>
              </div>

              <div ref={threadRef} className="min-h-0 flex-1 overflow-y-auto py-3 pr-1">
                <div className="flex min-h-full flex-col justify-end space-y-3">
                  {messages.length === 0 && !chatLoading && (
                    <div className="rounded-lg border border-dashed border-edge p-8 text-center text-xs text-muted">
                      Ask a question about this repository. Answers include line-level citations and the tools used.
                    </div>
                  )}
                  {messages.map((message) => (
                    <div
                      key={message.id}
                      className={`rounded-lg border p-3 text-sm ${
                        message.role === "user"
                          ? "ml-auto max-w-[85%] border-brand bg-brand-soft"
                          : message.role === "error"
                            ? "mr-auto max-w-[92%] border-red-500/40 bg-red-500/10 text-red-500"
                            : "mr-auto max-w-[92%] border-edge bg-surface"
                      }`}
                    >
                      <p className="whitespace-pre-wrap text-ink">{message.text}</p>
                      {message.response && (
                        <div className="mt-3 space-y-2">
                          <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                            <span className="cs-badge">
                              Confidence {Math.round(message.response.confidence * 100)}%
                            </span>
                            {message.response.insufficient_evidence && (
                              <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-amber-500">
                                Insufficient evidence — answer is guarded
                              </span>
                            )}
                            {message.response.tool_trace.map((trace) => (
                              <span key={trace.tool_name} className="cs-pill">
                                {trace.tool_name}
                              </span>
                            ))}
                          </div>
                          {message.response.citations.length > 0 && (
                            <div className="flex flex-wrap gap-2">
                              {message.response.citations.map((item) => (
                                <button
                                  key={`${item.file_path}-${item.start_line ?? 0}`}
                                  type="button"
                                  onClick={() =>
                                    void openPreview(
                                      item.file_path,
                                      item.start_line != null
                                        ? `${item.start_line}-${item.end_line ?? item.start_line}`
                                        : undefined,
                                      item.snippet,
                                    )
                                  }
                                  className="cs-badge font-mono"
                                >
                                  <Link2 size={11} className="mr-1 inline" />
                                  {citationLabel(item)}
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  ))}
                  {chatLoading && (
                    <div className="mr-auto flex items-center gap-2 rounded-lg border border-edge bg-surface px-3 py-2 text-xs text-muted">
                      <Loader2 size={13} className="animate-spin text-brand" />
                      Searching repository & synthesizing grounded answer...
                    </div>
                  )}
                </div>
              </div>

              <form
                onSubmit={handleAsk}
                className="mt-2 shrink-0 space-y-2 rounded-xl border border-edge bg-surface p-3 shadow-lg"
              >
                {pinned.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {pinned.map((path) => (
                      <button
                        key={path}
                        type="button"
                        onClick={() => setPinned((current) => current.filter((item) => item !== path))}
                        title="Unpin"
                        className="cs-pill font-mono"
                      >
                        <MessageSquare size={11} /> {path} <X size={11} />
                      </button>
                    ))}
                  </div>
                )}
                {attachment && (
                  <p className="flex items-center gap-2 text-xs text-muted">
                    <Paperclip size={12} /> {attachment.name}
                    <button type="button" onClick={() => setAttachment(null)} aria-label="Remove attachment">
                      <X size={12} />
                    </button>
                  </p>
                )}
                <div className="flex items-center gap-2">
                  <input
                    ref={fileRef}
                    type="file"
                    accept=".png,.jpg,.jpeg,.log,.txt,.json,.pdf"
                    className="hidden"
                    onChange={(event) => setAttachment(event.target.files?.[0] ?? null)}
                  />
                  <button
                    type="button"
                    onClick={() => fileRef.current?.click()}
                    title="Attach file"
                    aria-label="Attach file"
                    className="cs-btn-ghost px-2"
                  >
                    <Paperclip size={16} />
                  </button>
                  <input
                    ref={questionRef}
                    value={question}
                    onChange={(event) => setQuestion(event.target.value)}
                    placeholder="Ask a question about this repository..."
                    className="cs-input flex-1"
                  />
                  <button type="submit" disabled={chatLoading || !question.trim()} className="cs-btn">
                    {chatLoading ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
                    Ask
                  </button>
                </div>
              </form>
            </section>
          </div>

          <div
            aria-hidden={!isTreeOpen}
            className={`shrink-0 overflow-hidden transition-all duration-200 ease-in-out ${
              isTreeOpen
                ? "w-80 min-h-[32rem] opacity-100 xl:w-96 lg:sticky lg:top-[4.5rem] lg:max-h-[calc(100vh-5.5rem)]"
                : "w-0 opacity-0"
            }`}
          >
            <CodeTreePanel
              paths={paths}
              activeCategory={activeCategory}
              onPreview={(path) => void openPreview(path)}
              onAsk={pinFromTree}
            />
          </div>
        </div>
      </main>

      <CodePreviewModal target={preview} onClose={() => setPreview(null)} />

      {zoomed && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-6"
          role="dialog"
          aria-modal="true"
          onClick={() => setZoomed(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-4xl overflow-auto rounded-xl border border-edge bg-surface p-4"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between gap-3">
              <p className="truncate font-mono text-sm text-ink">
                {zoomed.page_or_asset || zoomed.file_path}
              </p>
              <button type="button" onClick={() => setZoomed(null)} aria-label="Close viewer">
                <X size={18} />
              </button>
            </div>
            {/^(https?:\/\/|data:image\/)/.test(zoomed.snippet.trim()) ? (
              <img src={zoomed.snippet.trim()} alt={zoomed.file_path} className="mx-auto max-h-[70vh]" />
            ) : (
              <CodeBlock code={zoomed.snippet || "No visual payload captured."} language="text" />
            )}
            <p className="mt-3 flex items-center gap-2 text-xs text-muted">
              <Search size={12} /> Modality: {zoomed.modality}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
