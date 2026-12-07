import { Loader2, X } from "lucide-react";
import { CodeBlock } from "./CodeBlock";

export interface PreviewTarget {
  path: string;
  snippet?: string;
  lines?: string;
  loading?: boolean;
  error?: string | null;
  truncated?: boolean;
  language?: string;
}

interface CodePreviewModalProps {
  target: PreviewTarget | null;
  onClose: () => void;
}

export function CodePreviewModal({ target, onClose }: CodePreviewModalProps) {
  if (!target) return null;

  const extension = target.language || target.path.slice(target.path.lastIndexOf(".") + 1) || "text";
  const code =
    target.snippet?.trim() ||
    `# No captured snippet for ${target.path}.\n# Ask a grounded question to retrieve line-level evidence.`;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      role="dialog"
      aria-modal="true"
      onClick={onClose}
    >
      <div
        className="flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden rounded-xl border border-edge bg-surface shadow-2xl"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-3 border-b border-edge px-4 py-3">
          <div className="min-w-0">
            <p className="truncate font-mono text-sm text-ink">{target.path}</p>
            <div className="flex items-center gap-2 text-xs text-muted">
              {target.lines && <span>{target.lines}</span>}
              {target.truncated && (
                <span className="rounded bg-amber-500/10 px-1.5 py-0.5 text-amber-500">
                  Preview truncated
                </span>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close preview"
            className="rounded-lg p-1 text-muted hover:bg-surface-alt hover:text-ink"
          >
            <X size={18} />
          </button>
        </div>
        <div className="overflow-auto p-4">
          {target.loading ? (
            <div className="flex items-center justify-center gap-2 py-12 text-xs text-muted">
              <Loader2 size={16} className="animate-spin text-brand" /> Loading file content...
            </div>
          ) : target.error ? (
            <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-500">
              {target.error}
            </div>
          ) : (
            <CodeBlock code={code} language={extension} />
          )}
        </div>
      </div>
    </div>
  );
}
