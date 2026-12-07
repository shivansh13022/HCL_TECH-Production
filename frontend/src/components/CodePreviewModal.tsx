import { X } from "lucide-react";
import { CodeBlock } from "./CodeBlock";

export interface PreviewTarget {
  path: string;
  snippet?: string;
  lines?: string;
}

interface CodePreviewModalProps {
  target: PreviewTarget | null;
  onClose: () => void;
}

export function CodePreviewModal({ target, onClose }: CodePreviewModalProps) {
  if (!target) return null;

  const extension = target.path.slice(target.path.lastIndexOf(".") + 1);
  const code = target.snippet?.trim() || `# No captured snippet for ${target.path}.\n# Ask a grounded question to retrieve line-level evidence.`;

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
            {target.lines && <p className="text-xs text-muted">{target.lines}</p>}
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
          <CodeBlock code={code} language={extension} />
        </div>
      </div>
    </div>
  );
}
