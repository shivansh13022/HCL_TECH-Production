import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  Bot,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  ExternalLink,
  FileCode2,
  FileImage,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  Link2,
  Loader2,
  Maximize2,
  MessageSquare,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Paperclip,
  Search,
  Send,
  Sparkles,
  Trash2,
  Wrench,
  X,
  ZoomIn,
} from "lucide-react";
import { apiClient, getStoredToken } from "../api/client";
import { useTheme } from "../context/ThemeContext";
import { ARTEFACT_CATEGORIES, countsFromStatus } from "../lib/artefacts";
import {
  appendChatMessage,
  clearChatMessages,
  createMessageId,
  deleteChatMessage,
  deleteSavedRepo,
  getChatMessages,
  type SavedChatMessage,
} from "../lib/history";
import { CodeBlock } from "../components/CodeBlock";
import { CodePreviewModal, type PreviewTarget } from "../components/CodePreviewModal";
import { CodeTreePanel } from "../components/CodeTreePanel";
import { MarkdownContent } from "../components/MarkdownContent";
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

type CenterTab = "overview" | "graph" | "diagrams" | "analysis" | "tests" | `file:${string}`;
type ChatMessage = SavedChatMessage;

const ANALYSIS_OPTIONS: { id: AnalysisType; label: string }[] = [
  { id: "architecture_consistency", label: "Architecture" },
  { id: "security", label: "Security" },
  { id: "log_rca", label: "Log RCA" },
  { id: "impact_analysis", label: "Impact" },
  { id: "flow_explanation", label: "Flow Trace" },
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

function RepoAssetImage({
  token,
  repoId,
  path,
  alt,
  className,
}: {
  token: string;
  repoId: string;
  path: string;
  alt: string;
  className?: string;
}) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    setErrorMsg(null);
    setBlobUrl(null);
    apiClient
      .getRepoAssetBlobUrl(token, repoId, path)
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        objectUrl = url;
        setBlobUrl(url);
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setErrorMsg(reason instanceof Error ? reason.message : "Asset load failed");
        }
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path, repoId, token]);

  if (errorMsg) {
    return (
      <div className="flex flex-col items-center justify-center rounded border border-dashed border-edge p-3 text-center text-xs text-muted">
        <span>Preview unavailable for {path}</span>
        <span className="mt-1 text-[11px] text-red-500">{errorMsg}</span>
      </div>
    );
  }
  if (!blobUrl) {
    return (
      <div className="flex items-center justify-center gap-2 p-4 text-xs text-muted">
        <Loader2 size={14} className="animate-spin text-brand" /> Loading {path}...
      </div>
    );
  }
  return <img src={blobUrl} alt={alt} className={className} />;
}

export function WorkspacePage() {
  const { repoId = "" } = useParams<{ repoId: string }>();
  const navigate = useNavigate();
  const { theme } = useTheme();
  const [token] = useState(() => getStoredToken() ?? "");

  const [statusData, setStatusData] = useState<RepoStatusResponse | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [repoFiles, setRepoFiles] = useState<RepoFileEntry[]>([]);
  const [repoGraph, setRepoGraph] = useState<RepoGraphResponse | null>(null);
  const [citations, setCitations] = useState<Citation[]>([]);
  const [activeCategory, setActiveCategory] = useState<string | null>(null);

  // 3-Pane IDE layout state
  const [isExplorerOpen, setIsExplorerOpen] = useState(true);
  const [isAgentOpen, setIsAgentOpen] = useState(true);
  const [activeTab, setActiveTab] = useState<CenterTab>("overview");
  const [openFiles, setOpenFiles] = useState<Record<string, PreviewTarget>>({});
  const [includeActiveFileInChat, setIncludeActiveFileInChat] = useState(true);
  const [copiedFile, setCopiedFile] = useState(false);

  // Center canvas sub-states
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

  // Chat state
  const [messages, setMessages] = useState<ChatMessage[]>(() => getChatMessages(repoId));
  const [question, setQuestion] = useState("");
  const [pinned, setPinned] = useState<string[]>([]);
  const [attachment, setAttachment] = useState<File | null>(null);
  const [chatLoading, setChatLoading] = useState(false);
  const [mentionIndex, setMentionIndex] = useState(0);
  const [openTools, setOpenTools] = useState<Record<string, boolean>>({});
  const [collapsedGraphs, setCollapsedGraphs] = useState<Record<string, boolean>>({});

  // Modals & image zoom scale
  const [modalPreview, setModalPreview] = useState<PreviewTarget | null>(null);
  const [zoomed, setZoomed] = useState<Citation | null>(null);
  const [imageScale, setImageScale] = useState<"fit" | "100" | "150">("fit");

  const questionRef = useRef<HTMLInputElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const threadRef = useRef<HTMLDivElement>(null);
  const treeSearchRef = useRef<HTMLInputElement>(null);

  const activeFilePath = activeTab.startsWith("file:") ? activeTab.slice(5) : null;
  const activeFileData = activeFilePath ? openFiles[activeFilePath] ?? null : null;

  const absorb = useCallback((payload: {
    citations?: Citation[];
    tool_trace?: ToolTrace[];
  }) => {
    setCitations((current) => {
      const map = new Map(current.map((item) => [item.file_path, item]));
      for (const item of payload.citations ?? []) map.set(item.file_path, item);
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
      // Files may not exist yet while cloning.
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

  // Poll repo status until ready (+ enrichment done) or failed; load file tree early!
  useEffect(() => {
    if (!token || !repoId) return;
    let cancelled = false;
    let timer: number | undefined;
    let assetsLoadedEarly = false;

    async function poll() {
      try {
        const result = await apiClient.getRepoStatus(token, repoId);
        if (cancelled) return;
        setStatusData(result);
        setStatusError(null);

        if (
          !assetsLoadedEarly &&
          (result.status === "parsing" || result.status === "indexing" || result.status === "ready")
        ) {
          assetsLoadedEarly = true;
          void loadRepoAssets();
        }

        if (result.status === "ready") {
          void loadRepoAssets();
          if (result.enrichment_status !== "enriching" && timer) {
            window.clearInterval(timer);
          }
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

  // Global keyboard shortcut: '/' or Cmd/Ctrl+K focuses Explorer search
  useEffect(() => {
    function onKeyDown(event: globalThis.KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const isTyping =
        target?.tagName === "INPUT" ||
        target?.tagName === "TEXTAREA" ||
        target?.tagName === "SELECT";
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setIsExplorerOpen(true);
        window.setTimeout(() => treeSearchRef.current?.focus(), 50);
      } else if (!isTyping && event.key === "/") {
        event.preventDefault();
        setIsExplorerOpen(true);
        window.setTimeout(() => treeSearchRef.current?.focus(), 50);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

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

  // @file autocomplete matches
  const mentionQuery = useMemo(() => {
    const match = question.match(/(?:^|\s)@([^\s]*)$/);
    return match ? match[1] : null;
  }, [question]);

  const mentionMatches = useMemo(() => {
    if (mentionQuery === null) return [];
    const needle = mentionQuery.toLowerCase();
    return paths.filter((p) => p.toLowerCase().includes(needle)).slice(0, 8);
  }, [mentionQuery, paths]);

  useEffect(() => {
    setMentionIndex(0);
  }, [mentionQuery]);

  // Context-aware prompt hints
  const promptHints = useMemo(() => {
    if (activeFilePath) {
      const name = activeFilePath.split("/").pop() || activeFilePath;
      return [
        `Explain ${name} and its key symbols`,
        `Trace dependencies of ${name}`,
        `Security & edge cases in ${name}`,
      ];
    }
    return [
      "Summarize the overall architecture",
      "Trace the primary request flow",
      "Audit auth & security boundaries",
    ];
  }, [activeFilePath]);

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

  async function openInEditor(path: string, lines?: string, fallbackSnippet?: string) {
    if (/\.(png|jpe?g|svg|webp|gif|ico|bmp)$/i.test(path)) {
      setActiveTab(`file:${path}`);
      setOpenFiles((prev) => ({
        ...prev,
        [path]: {
          path,
          snippet: fallbackSnippet || "",
          loading: false,
          language: "image",
        },
      }));
      return;
    }

    setActiveTab(`file:${path}`);
    setOpenFiles((prev) => ({
      ...prev,
      [path]: prev[path] ?? { path, lines, snippet: fallbackSnippet, loading: true, error: null },
    }));

    if (!token || !repoId) return;
    try {
      const fileData = await apiClient.getRepoFile(token, repoId, path);
      setOpenFiles((prev) => ({
        ...prev,
        [path]: {
          path: fileData.path,
          snippet: fileData.content,
          lines: lines ?? `1-${fileData.total_lines}`,
          loading: false,
          truncated: fileData.truncated,
          language: fileData.language,
        },
      }));
    } catch (reason) {
      setOpenFiles((prev) => ({
        ...prev,
        [path]: fallbackSnippet
          ? { path, lines, snippet: fallbackSnippet, loading: false }
          : {
              path,
              lines,
              loading: false,
              error: reason instanceof Error ? reason.message : "Failed to load file content",
            },
      }));
    }
  }

  function closeFileTab(path: string) {
    setOpenFiles((prev) => {
      const next = { ...prev };
      delete next[path];
      return next;
    });
    if (activeTab === `file:${path}`) {
      const remaining = Object.keys(openFiles).filter((k) => k !== path);
      setActiveTab(remaining.length > 0 ? `file:${remaining[remaining.length - 1]}` : "overview");
    }
  }

  function pinFromTree(path: string) {
    setPinned((current) => (current.includes(path) ? current : [...current, path]));
    setIsAgentOpen(true);
    setQuestion(`Explain the role and dependencies of ${path}`);
    questionRef.current?.focus();
  }

  function insertMention(path: string) {
    setQuestion((current) =>
      current.replace(/(?:^|\s)@([^\s]*)$/, (full) => {
        const prefix = full.startsWith(" ") ? " " : "";
        return `${prefix}${path} `;
      }),
    );
    setPinned((current) => (current.includes(path) ? current : [...current, path]));
    questionRef.current?.focus();
  }

  function handleQuestionKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (mentionMatches.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setMentionIndex((idx) => (idx + 1) % mentionMatches.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setMentionIndex((idx) => (idx - 1 + mentionMatches.length) % mentionMatches.length);
    } else if (event.key === "Tab" || (event.key === "Enter" && mentionQuery !== null)) {
      event.preventDefault();
      insertMention(mentionMatches[mentionIndex] ?? mentionMatches[0]);
    } else if (event.key === "Escape") {
      setQuestion((q) => q.replace(/(?:^|\s)@([^\s]*)$/, ""));
    }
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

  async function handleAsk(event?: FormEvent, overrideQuestion?: string) {
    event?.preventDefault();
    const trimmed = (overrideQuestion ?? question).trim();
    if (!trimmed || !token || !repoId || chatLoading) return;

    const userMessage = makeMessage("user", trimmed);
    setMessages((current) => [...current, userMessage]);
    appendChatMessage(repoId, userMessage);
    if (!overrideQuestion) setQuestion("");
    setChatLoading(true);
    try {
      const activePath =
        includeActiveFileInChat && activeFilePath ? activeFilePath : null;
      const options =
        attachment || pinned.length || activePath
          ? {
              attachment: attachment ?? undefined,
              context_paths: pinned,
              active_file: activePath,
            }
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

  async function handleCopyActiveFile() {
    if (!activeFileData?.snippet) return;
    try {
      await navigator.clipboard.writeText(activeFileData.snippet);
      setCopiedFile(true);
      window.setTimeout(() => setCopiedFile(false), 1500);
    } catch {
      // Ignore clipboard errors.
    }
  }

  const isIndexing =
    statusData !== null && statusData.status !== "ready" && statusData.status !== "failed";

  const fixedTabs: { id: CenterTab; label: string; icon: ReactNode }[] = [
    { id: "overview", label: "Overview", icon: <LayoutDashboard size={13} /> },
    { id: "graph", label: "Graph", icon: <Network size={13} /> },
    { id: "diagrams", label: `Diagrams (${imageAssets.length})`, icon: <FileImage size={13} /> },
    { id: "analysis", label: "Analysis", icon: <AlertTriangle size={13} /> },
    { id: "tests", label: "Unit Tests", icon: <FlaskConical size={13} /> },
  ];

  const openFileTabs = Object.keys(openFiles);

  const topCenterSlot = statusData ? (
    <div className="flex min-w-0 max-w-2xl items-center gap-2.5">
      <span className="truncate font-mono text-xs font-semibold text-ink" title={statusData.source}>
        {statusData.source || repoId}
      </span>
      {statusData.branch_or_commit && (
        <span className="hidden rounded bg-surface-alt px-1.5 py-0.5 font-mono text-[11px] text-muted sm:inline">
          {statusData.branch_or_commit}
        </span>
      )}
      <span
        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] ${
          statusData.status === "ready"
            ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-500"
            : statusData.status === "failed"
              ? "border-red-500/40 bg-red-500/10 text-red-500"
              : "border-brand bg-brand-soft text-brand"
        }`}
      >
        {isIndexing && <Loader2 size={10} className="animate-spin" />}
        {isIndexing ? `${statusData.status} ${statusData.progress_percent ?? 10}%` : statusData.status}
      </span>
      {statusData.enrichment_status === "enriching" && (
        <span className="hidden items-center gap-1 rounded-full border border-brand/40 bg-brand-soft px-2 py-0.5 text-[11px] text-brand lg:inline-flex">
          <Loader2 size={10} className="animate-spin" />
          Enriching {statusData.enrichment_remaining ?? 0} image(s)
        </span>
      )}
    </div>
  ) : undefined;

  const topRightSlot = (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        onClick={() => setIsExplorerOpen((v) => !v)}
        className={`cs-btn-ghost px-2 py-1 text-xs ${isExplorerOpen ? "border-brand/50 text-brand" : ""}`}
        title="Toggle File Explorer"
      >
        {isExplorerOpen ? <PanelLeftClose size={14} /> : <PanelLeftOpen size={14} />}
      </button>
      <button
        type="button"
        onClick={() => setIsAgentOpen((v) => !v)}
        className={`cs-btn-ghost px-2 py-1 text-xs ${isAgentOpen ? "border-brand/50 text-brand" : ""}`}
        title="Toggle Agent Chat"
      >
        {isAgentOpen ? <PanelRightClose size={14} /> : <PanelRightOpen size={14} />}
      </button>
      <button
        type="button"
        onClick={() => {
          if (!window.confirm(`Delete workspace "${statusData?.source || repoId}" and its index?`)) {
            return;
          }
          void apiClient
            .deleteRepo(token, repoId)
            .catch(() => null)
            .finally(() => {
              deleteSavedRepo(repoId);
              navigate("/ingest", { replace: true });
            });
        }}
        title="Delete this workspace"
        className="cs-btn-ghost px-2 py-1 text-xs text-muted hover:border-red-500/40 hover:text-red-500"
      >
        <Trash2 size={13} />
      </button>
    </div>
  );

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-app text-ink">
      <TopNav repoId={repoId} centerSlot={topCenterSlot} rightSlot={topRightSlot} />

      {/* Slim live indexing progress bar directly below header */}
      {isIndexing && statusData && (
        <div className="shrink-0 border-b border-edge bg-surface px-4 py-1.5">
          <div className="flex items-center justify-between gap-3 text-[11px] text-muted">
            <span className="truncate">{statusData.current_stage || "Indexing repository..."}</span>
            <span className="shrink-0 font-mono text-brand">
              {statusData.files_processed}
              {statusData.total_files ? `/${statusData.total_files}` : ""} files ·{" "}
              {statusData.progress_percent ?? 10}%
            </span>
          </div>
          <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-surface-alt">
            <div
              className="h-full bg-brand transition-all duration-300"
              style={{ width: `${Math.max(4, statusData.progress_percent ?? 10)}%` }}
            />
          </div>
        </div>
      )}

      {/* Main 3-Pane Antigravity IDE Workspace */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* LEFT PANE: Explorer Sidebar */}
        {isExplorerOpen && (
          <aside className="flex w-64 shrink-0 flex-col border-r border-edge bg-surface xl:w-72">
            <div className="flex flex-wrap gap-1 border-b border-edge p-2">
              <button
                type="button"
                onClick={() => setActiveCategory(null)}
                className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition ${
                  activeCategory === null
                    ? "bg-brand-soft text-brand"
                    : "text-muted hover:bg-surface-alt hover:text-ink"
                }`}
              >
                All ({paths.length})
              </button>
              {ARTEFACT_CATEGORIES.filter((c) => (counts[c.id] ?? 0) > 0).map((cat) => (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => setActiveCategory(activeCategory === cat.id ? null : cat.id)}
                  className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition ${
                    activeCategory === cat.id
                      ? "bg-brand-soft text-brand"
                      : "text-muted hover:bg-surface-alt hover:text-ink"
                  }`}
                  title={cat.label}
                >
                  {cat.short} {counts[cat.id]}
                </button>
              ))}
            </div>
            <div className="min-h-0 flex-1 [&>aside]:h-full [&>aside]:rounded-none [&>aside]:border-0">
              <CodeTreePanel
                paths={paths}
                activeCategory={activeCategory}
                activeFilePath={activeFilePath}
                searchInputRef={treeSearchRef}
                onPreview={(path) => void openInEditor(path)}
                onAsk={pinFromTree}
              />
            </div>
          </aside>
        )}

        {/* CENTER PANE: Tabbed Editor & Workspace Canvas */}
        <main className="flex min-w-0 flex-1 flex-col bg-app">
          {/* IDE Tab Strip */}
          <div className="flex shrink-0 items-center gap-1 overflow-x-auto border-b border-edge bg-surface px-2 py-1.5">
            {fixedTabs.map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  activeTab === tab.id
                    ? "bg-brand-soft text-brand"
                    : "text-muted hover:bg-surface-alt hover:text-ink"
                }`}
              >
                {tab.icon}
                {tab.label}
              </button>
            ))}

            {openFileTabs.length > 0 && <span className="mx-1 h-4 w-px shrink-0 bg-edge" />}

            {openFileTabs.map((filePath) => {
              const tabId: CenterTab = `file:${filePath}`;
              const fileName = filePath.split("/").pop() || filePath;
              const selected = activeTab === tabId;
              return (
                <div
                  key={filePath}
                  className={`group inline-flex shrink-0 items-center gap-1 rounded-md border px-2 py-1 text-xs transition ${
                    selected
                      ? "border-brand/40 bg-brand-soft text-brand"
                      : "border-transparent bg-surface-alt/50 text-muted hover:text-ink"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setActiveTab(tabId)}
                    title={filePath}
                    className="inline-flex items-center gap-1.5 font-mono"
                  >
                    <FileCode2 size={12} />
                    <span>{fileName}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => closeFileTab(filePath)}
                    aria-label={`Close ${fileName}`}
                    className="rounded p-0.5 opacity-60 hover:bg-surface hover:opacity-100"
                  >
                    <X size={11} />
                  </button>
                </div>
              );
            })}
          </div>

          {/* Center Tab Body */}
          <div className="min-h-0 flex-1 overflow-auto p-4">
            {statusError && (
              <div className="mb-3 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-500">
                {statusError}
              </div>
            )}

            {activeTab === "overview" && (
              <div className="mx-auto max-w-4xl space-y-4">
                <div className="cs-card p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-brand">
                        Workspace Overview
                      </p>
                      <h1 className="mt-1 font-mono text-base font-bold text-ink">
                        {statusData?.source || repoId}
                      </h1>
                      <p className="mt-1 text-xs text-muted">
                        repo_id: <span className="font-mono">{repoId}</span>
                        {statusData?.branch_or_commit && ` · ${statusData.branch_or_commit}`}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => setActiveTab("graph")}
                        className="cs-btn-ghost text-xs"
                      >
                        <Network size={13} /> View Dependency Graph
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setActiveTab("analysis");
                          void runAnalysis("security");
                        }}
                        className="cs-btn-ghost text-xs"
                      >
                        <AlertTriangle size={13} /> Run Security Scan
                      </button>
                    </div>
                  </div>

                  <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-lg border border-edge bg-surface-alt p-3">
                      <p className="text-[11px] text-muted">Indexed Paths</p>
                      <p className="mt-1 text-xl font-bold text-ink">{paths.length}</p>
                    </div>
                    <div className="rounded-lg border border-edge bg-surface-alt p-3">
                      <p className="text-[11px] text-muted">Vector Chunks</p>
                      <p className="mt-1 text-xl font-bold text-ink">{statusData?.chunk_count ?? 0}</p>
                    </div>
                    <div className="rounded-lg border border-edge bg-surface-alt p-3">
                      <p className="text-[11px] text-muted">Graph Edges</p>
                      <p className="mt-1 text-xl font-bold text-ink">{repoGraph?.edges.length ?? 0}</p>
                    </div>
                    <div className="rounded-lg border border-edge bg-surface-alt p-3">
                      <p className="text-[11px] text-muted">Visual Assets</p>
                      <p className="mt-1 text-xl font-bold text-ink">{imageAssets.length}</p>
                    </div>
                  </div>
                </div>

                <div className="cs-card p-5">
                  <h2 className="text-sm font-semibold text-ink">Artefact Breakdown</h2>
                  <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                    {ARTEFACT_CATEGORIES.map((cat) => (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => {
                          setActiveCategory(cat.id);
                          setIsExplorerOpen(true);
                        }}
                        className="flex items-center justify-between rounded-lg border border-edge bg-surface-alt px-3 py-2 text-left text-xs transition hover:border-brand"
                      >
                        <span className="text-muted">{cat.short}</span>
                        <span className="font-mono font-semibold text-ink">{counts[cat.id] ?? 0}</span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {activeFilePath && activeFileData && (
              <div className="cs-card flex h-full flex-col overflow-hidden">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-edge bg-surface-alt/60 px-4 py-2">
                  <div className="flex min-w-0 items-center gap-2">
                    {activeFileData.language === "image" ? (
                      <FileImage size={14} className="shrink-0 text-brand" />
                    ) : (
                      <FileCode2 size={14} className="shrink-0 text-brand" />
                    )}
                    <span className="truncate font-mono text-xs font-semibold text-ink">
                      {activeFileData.path}
                    </span>
                    {activeFileData.lines && (
                      <span className="cs-badge font-mono">L{activeFileData.lines}</span>
                    )}
                    {activeFileData.truncated && (
                      <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[11px] text-amber-500">
                        Truncated
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {activeFileData.language === "image" && (
                      <div className="mr-1 flex items-center gap-1">
                        {(["fit", "100", "150"] as const).map((sc) => (
                          <button
                            key={sc}
                            type="button"
                            onClick={() => setImageScale(sc)}
                            className={`cs-pill px-2 py-0.5 text-[11px] ${
                              imageScale === sc ? "border-brand bg-brand-soft text-brand" : ""
                            }`}
                          >
                            {sc === "fit" ? "Fit" : `${sc}%`}
                          </button>
                        ))}
                      </div>
                    )}
                    <button
                      type="button"
                      onClick={() => setIncludeActiveFileInChat((v) => !v)}
                      className={`cs-pill cursor-pointer text-xs ${
                        includeActiveFileInChat ? "border-brand bg-brand-soft text-brand font-medium" : ""
                      }`}
                    >
                      <Sparkles size={11} />
                      {includeActiveFileInChat ? "In Chat Context" : "Add to Chat"}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setIncludeActiveFileInChat(true);
                        setIsAgentOpen(true);
                        setQuestion(
                          activeFileData.language === "image"
                            ? `Describe ${activeFileData.path} and cross-check its components with the source code`
                            : `Explain ${activeFileData.path} and its main responsibilities`,
                        );
                        questionRef.current?.focus();
                      }}
                      className="cs-btn-ghost px-2.5 py-1 text-xs"
                    >
                      <MessageSquare size={12} /> Ask Agent
                    </button>
                    {activeFileData.language !== "image" && (
                      <button
                        type="button"
                        onClick={() => void handleCopyActiveFile()}
                        className="cs-btn-ghost px-2 py-1 text-xs"
                        title="Copy file"
                      >
                        {copiedFile ? <Check size={12} className="text-emerald-500" /> : <Copy size={12} />}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        activeFileData.language === "image"
                          ? setZoomed({
                              file_path: activeFileData.path,
                              modality: "image",
                              snippet: activeFileData.snippet || "",
                              page_or_asset: activeFileData.path,
                            })
                          : setModalPreview(activeFileData)
                      }
                      className="cs-btn-ghost px-2 py-1 text-xs"
                      title="Expand fullscreen"
                    >
                      <Maximize2 size={12} />
                    </button>
                  </div>
                </div>
                <div className="min-h-0 flex-1 overflow-auto p-3">
                  {activeFileData.loading ? (
                    <div className="flex items-center justify-center gap-2 py-16 text-xs text-muted">
                      <Loader2 size={16} className="animate-spin text-brand" /> Loading {activeFileData.path}...
                    </div>
                  ) : activeFileData.error ? (
                    <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-500">
                      {activeFileData.error}
                    </div>
                  ) : activeFileData.language === "image" ? (
                    <div className="flex min-h-full items-center justify-center rounded-lg border border-edge bg-surface-alt p-4">
                      <RepoAssetImage
                        token={token}
                        repoId={repoId}
                        path={activeFileData.path}
                        alt={activeFileData.path}
                        className={
                          imageScale === "fit"
                            ? "max-h-[70vh] max-w-full rounded object-contain"
                            : imageScale === "100"
                              ? "max-w-none rounded"
                              : "w-[150%] max-w-none rounded"
                        }
                      />
                    </div>
                  ) : (
                    <CodeBlock
                      code={activeFileData.snippet || ""}
                      language={
                        activeFileData.language ||
                        activeFileData.path.slice(activeFileData.path.lastIndexOf(".") + 1) ||
                        "text"
                      }
                    />
                  )}
                </div>
              </div>
            )}

            {activeTab === "graph" && (
              <div className="cs-card p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold">Repository Dependency & Architecture Graph</h2>
                    <p className="text-xs text-muted">Derived from AST imports and indexed paths.</p>
                  </div>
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

            {activeTab === "diagrams" && (
              <div className="cs-card p-4">
                <h2 className="text-sm font-semibold">Visual Diagrams & Screenshots ({imageAssets.length})</h2>
                <p className="mt-1 mb-4 text-xs text-muted">
                  Click any image to inspect full-size. Ask the Agent about any diagram to cross-check it with code.
                </p>
                {imageAssets.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-edge p-10 text-center text-xs text-muted">
                    No image files or diagram citations found in this repository.
                  </div>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {imageAssets.map((item) => (
                      <button
                        key={item.file_path}
                        type="button"
                        onClick={() => setZoomed(item)}
                        className="flex flex-col gap-2 rounded-lg border border-edge bg-surface-alt p-3 text-left transition hover:border-brand"
                      >
                        <div className="flex w-full items-center gap-2">
                          <FileImage size={14} className="shrink-0 text-brand" />
                          <span className="min-w-0 flex-1 truncate font-mono text-xs text-ink">
                            {item.page_or_asset || item.file_path}
                          </span>
                          <ZoomIn size={13} className="text-muted" />
                        </div>
                        <RepoAssetImage
                          token={token}
                          repoId={repoId}
                          path={item.file_path}
                          alt={item.file_path}
                          className="h-32 w-full rounded border border-edge bg-surface object-contain"
                        />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {activeTab === "analysis" && (
              <div className="cs-card p-4">
                <div className="mb-4 flex flex-wrap items-center gap-2">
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
                    className="cs-btn py-1.5 text-xs"
                  >
                    {analysisLoading ? <Loader2 size={12} className="animate-spin" /> : null}
                    {analysisLoading ? "Analyzing..." : "Run Analysis"}
                  </button>
                </div>
                {analysisError && <p className="mb-3 text-xs text-red-500">{analysisError}</p>}
                {findings.length === 0 ? (
                  <p className="text-xs text-muted">
                    Select an analysis mode and click &ldquo;Run Analysis&rdquo; to inspect this repository.
                  </p>
                ) : (
                  <ul className="space-y-3">
                    {findings.map((finding, index) => (
                      <li key={index} className="rounded-lg border border-edge bg-surface-alt p-4">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`rounded-full border px-2 py-0.5 text-xs ${severityClass(severityOf(finding.severity))}`}
                          >
                            {severityOf(finding.severity)}
                          </span>
                          <span className="text-sm font-semibold text-ink">{finding.title}</span>
                        </div>
                        <div className="mt-2">
                          <MarkdownContent
                            content={finding.description}
                            knownPaths={paths}
                            onOpenFile={(p) => void openInEditor(p)}
                          />
                        </div>
                        {finding.citations.length > 0 && (
                          <div className="mt-3 flex flex-wrap gap-1.5">
                            {finding.citations.map((item) => (
                              <button
                                key={`${item.file_path}-${item.start_line ?? 0}`}
                                type="button"
                                onClick={() =>
                                  void openInEditor(
                                    item.file_path,
                                    item.start_line != null
                                      ? `${item.start_line}-${item.end_line ?? item.start_line}`
                                      : undefined,
                                    item.snippet,
                                  )
                                }
                                className="cs-badge font-mono hover:underline"
                              >
                                {citationLabel(item)}
                              </button>
                            ))}
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {activeTab === "tests" && (
              <div className="cs-card p-4">
                <h2 className="mb-3 text-sm font-semibold">Generate Unit Tests</h2>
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
                    <MarkdownContent
                      content={testResult.explanation}
                      knownPaths={paths}
                      onOpenFile={(p) => void openInEditor(p)}
                    />
                    <CodeBlock
                      code={testResult.test_code}
                      language={languageForFramework(testResult.framework, testResult.target_path)}
                    />
                  </div>
                )}
              </div>
            )}
          </div>
        </main>

        {/* RIGHT PANE: Antigravity Agent Chat */}
        {isAgentOpen && (
          <aside className="flex w-[380px] shrink-0 flex-col border-l border-edge bg-surface xl:w-[460px]">
            <div className="flex shrink-0 items-center justify-between border-b border-edge px-3.5 py-2.5">
              <div className="flex items-center gap-2">
                <Bot size={15} className="text-brand" />
                <h2 className="text-xs font-semibold uppercase tracking-wide text-ink">
                  CodeSense Agent
                </h2>
                <span className="cs-badge">{messages.length}</span>
              </div>
              {messages.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setMessages([]);
                    clearChatMessages(repoId);
                  }}
                  className="cs-btn-ghost px-2 py-1 text-[11px] text-muted hover:text-red-500"
                  title="Clear chat history"
                >
                  <Trash2 size={11} /> Clear
                </button>
              )}
            </div>

            <div ref={threadRef} className="min-h-0 flex-1 overflow-y-auto px-3.5 py-3">
              <div className="flex min-h-full flex-col justify-end space-y-3">
                {messages.length === 0 && !chatLoading && (
                  <div className="rounded-xl border border-dashed border-edge bg-surface-alt/40 p-5 text-center text-xs text-muted">
                    <p className="font-medium text-ink">Ask anything about this codebase</p>
                    <p className="mt-1">
                      Open any file in the editor to attach it automatically, or type{" "}
                      <code className="rounded bg-surface-alt px-1 py-0.5 font-mono">@</code> to reference files.
                    </p>
                  </div>
                )}

                {messages.map((message) => {
                  const resp = message.response;
                  const toolsExpanded = Boolean(openTools[message.id]);
                  const graphOpen = !collapsedGraphs[message.id];

                  if (message.role === "user") {
                    return (
                      <div
                        key={message.id}
                        className="group relative ml-auto max-w-[85%] rounded-2xl rounded-br-sm border border-brand/40 bg-brand-soft px-3.5 py-2.5 text-sm text-ink"
                      >
                        <button
                          type="button"
                          onClick={() => {
                            setMessages((cur) => cur.filter((m) => m.id !== message.id));
                            deleteChatMessage(repoId, message.id);
                          }}
                          title="Delete message"
                          aria-label="Delete message"
                          className="absolute right-1.5 top-1.5 rounded p-0.5 text-muted opacity-0 transition hover:text-red-500 group-hover:opacity-100"
                        >
                          <X size={11} />
                        </button>
                        <p className="whitespace-pre-wrap pr-4">{message.text}</p>
                      </div>
                    );
                  }

                  if (message.role === "error") {
                    return (
                      <div
                        key={message.id}
                        className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-500"
                      >
                        {message.text}
                      </div>
                    );
                  }

                  return (
                    <div
                      key={message.id}
                      className="group relative rounded-xl border border-edge bg-surface-alt/40 p-3.5 text-sm"
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setMessages((cur) => cur.filter((m) => m.id !== message.id));
                          deleteChatMessage(repoId, message.id);
                        }}
                        title="Delete message"
                        aria-label="Delete message"
                        className="absolute right-2 top-2 rounded p-0.5 text-muted opacity-0 transition hover:bg-surface hover:text-red-500 group-hover:opacity-100"
                      >
                        <X size={12} />
                      </button>

                      {/* Collapsible Antigravity-style Tool Steps Accordion */}
                      {resp && resp.tool_trace.length > 0 && (
                        <div className="mb-2.5">
                          <button
                            type="button"
                            onClick={() =>
                              setOpenTools((cur) => ({ ...cur, [message.id]: !toolsExpanded }))
                            }
                            className="inline-flex items-center gap-1.5 rounded-md border border-edge bg-surface px-2 py-1 text-[11px] text-muted hover:text-ink"
                          >
                            <Wrench size={11} className="text-brand" />
                            <span>Used {resp.tool_trace.length} tool step(s)</span>
                            <span className="font-mono text-brand">
                              · {Math.round(resp.confidence * 100)}%
                            </span>
                            {toolsExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                          </button>
                          {toolsExpanded && (
                            <ul className="mt-1.5 space-y-1 rounded-lg border border-edge bg-surface p-2 text-[11px] text-muted">
                              {resp.tool_trace.map((tr, idx) => (
                                <li key={`${tr.tool_name}-${idx}`} className="truncate font-mono">
                                  <span className="text-brand">{tr.tool_name}</span>({tr.input_summary}) →{" "}
                                  {tr.output_summary}
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>
                      )}

                      {resp?.insufficient_evidence && (
                        <div className="mb-2 rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-[11px] text-amber-500">
                          Insufficient evidence — answer is guarded
                        </div>
                      )}

                      <MarkdownContent
                        content={message.text}
                        knownPaths={paths}
                        onOpenFile={(p) => void openInEditor(p)}
                      />

                      {resp && (
                        <div className="mt-3 space-y-2.5">
                          {resp.citations.length > 0 && (
                            <div className="flex flex-wrap gap-1.5">
                              {resp.citations.map((item) => (
                                <button
                                  key={`${item.file_path}-${item.start_line ?? 0}`}
                                  type="button"
                                  onClick={() =>
                                    void openInEditor(
                                      item.file_path,
                                      item.start_line != null
                                        ? `${item.start_line}-${item.end_line ?? item.start_line}`
                                        : undefined,
                                      item.snippet,
                                    )
                                  }
                                  className="cs-badge font-mono text-[11px] hover:underline"
                                  title="Open in Editor"
                                >
                                  <Link2 size={10} className="mr-1 inline" />
                                  {citationLabel(item)}
                                </button>
                              ))}
                            </div>
                          )}

                          {resp.related_links && resp.related_links.length > 0 && (
                            <div className="rounded-lg border border-edge bg-surface p-2">
                              <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-muted">
                                Related Files & Dependencies
                              </p>
                              <div className="flex flex-wrap gap-1">
                                {resp.related_links.map((link) => (
                                  <button
                                    key={`${link.kind}-${link.file_path}`}
                                    type="button"
                                    onClick={() => void openInEditor(link.file_path)}
                                    className="cs-pill font-mono text-[11px]"
                                    title={link.file_path}
                                  >
                                    {link.kind === "diagram" ? (
                                      <FileImage size={10} className="text-brand" />
                                    ) : link.kind === "dependency" ? (
                                      <GitBranch size={10} className="text-emerald-500" />
                                    ) : (
                                      <FileCode2 size={10} className="text-brand" />
                                    )}
                                    {link.label}
                                    <ExternalLink size={9} className="opacity-60" />
                                  </button>
                                ))}
                              </div>
                            </div>
                          )}

                          {resp.visual_artifacts && resp.visual_artifacts.length > 0 && (
                            <div className="grid gap-2">
                              {resp.visual_artifacts.map((art) => (
                                <button
                                  key={art.file_path}
                                  type="button"
                                  onClick={() => setZoomed(art)}
                                  className="rounded-lg border border-edge bg-surface p-2 text-left hover:border-brand"
                                >
                                  <div className="mb-1 flex items-center justify-between font-mono text-[11px] text-muted">
                                    <span className="truncate">{art.file_path}</span>
                                    <ZoomIn size={12} />
                                  </div>
                                  <RepoAssetImage
                                    token={token}
                                    repoId={repoId}
                                    path={art.file_path}
                                    alt={art.file_path}
                                    className="max-h-36 w-full rounded object-contain"
                                  />
                                </button>
                              ))}
                            </div>
                          )}

                          {resp.mermaid_diagram && (
                            <div className="rounded-lg border border-edge bg-surface p-2">
                              <button
                                type="button"
                                onClick={() =>
                                  setCollapsedGraphs((cur) => ({
                                    ...cur,
                                    [message.id]: graphOpen,
                                  }))
                                }
                                className="flex w-full items-center justify-between text-[11px] font-medium text-ink"
                              >
                                <span className="flex items-center gap-1.5">
                                  <Network size={12} className="text-brand" />
                                  Question Dependency Graph
                                </span>
                                {graphOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                              </button>
                              {graphOpen && (
                                <div className="mt-2">
                                  <MermaidDiagram definition={resp.mermaid_diagram} theme={theme} />
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}

                {chatLoading && (
                  <div className="flex items-center gap-2 rounded-xl border border-edge bg-surface-alt px-3 py-2 text-xs text-muted">
                    <Loader2 size={13} className="animate-spin text-brand" />
                    Investigating codebase & synthesizing grounded answer...
                  </div>
                )}
              </div>
            </div>

            {/* Bottom-pinned Composer */}
            <div className="shrink-0 border-t border-edge bg-surface p-3">
              <div className="mb-2 flex flex-wrap gap-1">
                {promptHints.map((hint) => (
                  <button
                    key={hint}
                    type="button"
                    disabled={chatLoading}
                    onClick={() => void handleAsk(undefined, hint)}
                    className="cs-pill cursor-pointer text-[11px]"
                  >
                    <Sparkles size={10} className="text-brand" />
                    {hint}
                  </button>
                ))}
              </div>

              <form onSubmit={handleAsk} className="relative space-y-2">
                {mentionMatches.length > 0 && (
                  <div className="absolute bottom-full left-0 right-0 z-20 mb-2 max-h-48 overflow-auto rounded-xl border border-edge bg-surface p-1.5 shadow-xl">
                    <p className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-muted">
                      Attach file (@) — ↑↓ navigate, Tab/Enter select
                    </p>
                    {mentionMatches.map((matchPath, idx) => (
                      <button
                        key={matchPath}
                        type="button"
                        onClick={() => insertMention(matchPath)}
                        className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left font-mono text-xs ${
                          idx === mentionIndex
                            ? "bg-brand-soft text-brand"
                            : "text-ink hover:bg-surface-alt"
                        }`}
                      >
                        <FileCode2 size={12} className="shrink-0" />
                        <span className="truncate">{matchPath}</span>
                      </button>
                    ))}
                  </div>
                )}

                {(pinned.length > 0 || (includeActiveFileInChat && activeFilePath)) && (
                  <div className="flex flex-wrap gap-1">
                    {includeActiveFileInChat && activeFilePath && (
                      <button
                        type="button"
                        onClick={() => setIncludeActiveFileInChat(false)}
                        title="Active open file in editor (click to exclude)"
                        className="cs-pill border-brand/40 bg-brand-soft font-mono text-[11px] text-brand"
                      >
                        <FileCode2 size={10} /> {activeFilePath.split("/").pop()} <X size={10} />
                      </button>
                    )}
                    {pinned.map((path) => (
                      <button
                        key={path}
                        type="button"
                        onClick={() => setPinned((current) => current.filter((item) => item !== path))}
                        title={`Unpin ${path}`}
                        className="cs-pill font-mono text-[11px]"
                      >
                        <MessageSquare size={10} /> {path.split("/").pop()} <X size={10} />
                      </button>
                    ))}
                  </div>
                )}

                {attachment && (
                  <p className="flex items-center gap-2 text-xs text-muted">
                    <Paperclip size={11} /> {attachment.name}
                    <button type="button" onClick={() => setAttachment(null)} aria-label="Remove attachment">
                      <X size={11} />
                    </button>
                  </p>
                )}

                <div className="flex items-center gap-1.5">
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
                    title="Attach screenshot or log file"
                    aria-label="Attach file"
                    className="cs-btn-ghost px-2 py-2"
                  >
                    <Paperclip size={14} />
                  </button>
                  <input
                    ref={questionRef}
                    value={question}
                    onChange={(event) => setQuestion(event.target.value)}
                    onKeyDown={handleQuestionKeyDown}
                    placeholder={
                      activeFilePath && includeActiveFileInChat
                        ? `Ask about ${activeFilePath.split("/").pop()} or @file...`
                        : "Ask a question (type @ for files)..."
                    }
                    className="cs-input flex-1 text-xs"
                  />
                  <button
                    type="submit"
                    disabled={chatLoading || !question.trim()}
                    className="cs-btn px-3 py-2 text-xs"
                  >
                    {chatLoading ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />}
                  </button>
                </div>
              </form>
            </div>
          </aside>
        )}
      </div>

      <CodePreviewModal target={modalPreview} onClose={() => setModalPreview(null)} />

      {zoomed && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-6"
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
            ) : /\.(png|jpe?g|svg|webp|gif|ico|bmp)$/i.test(zoomed.file_path) ? (
              <RepoAssetImage
                token={token}
                repoId={repoId}
                path={zoomed.file_path}
                alt={zoomed.file_path}
                className="mx-auto max-h-[70vh] rounded border border-edge"
              />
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
