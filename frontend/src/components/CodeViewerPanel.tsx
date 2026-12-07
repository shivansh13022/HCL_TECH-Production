import { useState } from "react";
import { Check, Copy, FileCode2, Loader2, Maximize2, MessageSquare, Sparkles, X } from "lucide-react";
import { CodeBlock } from "./CodeBlock";
import type { PreviewTarget } from "./CodePreviewModal";

interface CodeViewerPanelProps {
  target: PreviewTarget | null;
  includeInChat: boolean;
  onToggleIncludeInChat: () => void;
  onAskAboutFile: (path: string) => void;
  onExpandModal: () => void;
  onClose: () => void;
}

export function CodeViewerPanel({
  target,
  includeInChat,
  onToggleIncludeInChat,
  onAskAboutFile,
  onExpandModal,
  onClose,
}: CodeViewerPanelProps) {
  const [copied, setCopied] = useState(false);

  if (!target) return null;

  const extension = target.language || target.path.slice(target.path.lastIndexOf(".") + 1) || "text";
  const code =
    target.snippet?.trim() ||
    `# No captured snippet for ${target.path}.\n# Ask a grounded question to retrieve line-level evidence.`;

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Ignore clipboard errors in restricted browsers.
    }
  }

  return (
    <section className="cs-card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-edge bg-surface-alt/60 px-4 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <FileCode2 size={15} className="shrink-0 text-brand" />
          <p className="truncate font-mono text-xs font-semibold text-ink" title={target.path}>
            {target.path}
          </p>
          {target.lines && <span className="cs-badge font-mono">L{target.lines}</span>}
          <span className="cs-pill font-mono uppercase">{extension}</span>
          {target.truncated && (
            <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[11px] text-amber-500">
              Truncated
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={onToggleIncludeInChat}
            title="Include this open file as active context when asking questions"
            className={`cs-pill cursor-pointer text-xs ${
              includeInChat ? "border-brand bg-brand-soft text-brand font-medium" : ""
            }`}
          >
            <Sparkles size={11} />
            {includeInChat ? "In Chat Context" : "Add to Chat Context"}
          </button>
          <button
            type="button"
            onClick={() => onAskAboutFile(target.path)}
            className="cs-btn-ghost px-2.5 py-1 text-xs"
            title="Ask a question about this file"
          >
            <MessageSquare size={12} />
            Ask
          </button>
          <button
            type="button"
            onClick={() => void handleCopy()}
            className="cs-btn-ghost px-2 py-1 text-xs"
            title="Copy file content"
          >
            {copied ? <Check size={12} className="text-emerald-500" /> : <Copy size={12} />}
          </button>
          <button
            type="button"
            onClick={onExpandModal}
            className="cs-btn-ghost px-2 py-1 text-xs"
            title="Expand full modal"
            aria-label="Expand full modal"
          >
            <Maximize2 size={12} />
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-muted hover:bg-surface-alt hover:text-ink"
            title="Close viewer"
            aria-label="Close code viewer"
          >
            <X size={14} />
          </button>
        </div>
      </div>

      <div className="max-h-[22rem] overflow-auto p-3">
        {target.loading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-xs text-muted">
            <Loader2 size={15} className="animate-spin text-brand" /> Loading {target.path}...
          </div>
        ) : target.error ? (
          <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-500">
            {target.error}
          </div>
        ) : (
          <CodeBlock code={code} language={extension} />
        )}
      </div>
    </section>
  );
}
