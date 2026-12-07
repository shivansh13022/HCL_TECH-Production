import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Check, Copy, FileCode2 } from "lucide-react";
import { CodeBlock } from "./CodeBlock";

interface MarkdownContentProps {
  content: string;
  knownPaths?: string[];
  onOpenFile?: (path: string) => void;
}

function CopyableCodeBlock({ code, language }: { code: string; language: string }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Ignore clipboard errors.
    }
  }

  return (
    <div className="my-2 overflow-hidden rounded-lg border border-edge bg-surface-alt">
      <div className="flex items-center justify-between border-b border-edge px-3 py-1 text-[11px] text-muted">
        <span className="font-mono uppercase">{language || "text"}</span>
        <button
          type="button"
          onClick={() => void handleCopy()}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] hover:bg-surface hover:text-ink"
        >
          {copied ? <Check size={11} className="text-emerald-500" /> : <Copy size={11} />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <div className="[&_pre]:border-0 [&_pre]:rounded-none">
        <CodeBlock code={code} language={language || "text"} />
      </div>
    </div>
  );
}

export function MarkdownContent({ content, knownPaths = [], onOpenFile }: MarkdownContentProps) {
  const pathIndex = useMemo(() => {
    const exact = new Set(knownPaths);
    const byLower = new Map<string, string>();
    for (const p of knownPaths) {
      byLower.set(p.toLowerCase(), p);
    }
    return { exact, byLower };
  }, [knownPaths]);

  function resolveRepoPath(rawText: string): string | null {
    const cleaned = rawText.trim().replace(/:\d+(?:-\d+)?$/, "");
    if (!cleaned || cleaned.includes(" ") || cleaned.length > 180) return null;
    if (pathIndex.exact.has(cleaned)) return cleaned;
    const lowerHit = pathIndex.byLower.get(cleaned.toLowerCase());
    if (lowerHit) return lowerHit;
    if (cleaned.includes("/") || /\.[a-z0-9]{1,6}$/i.test(cleaned)) {
      const suffix = "/" + cleaned.toLowerCase();
      for (const p of knownPaths) {
        if (p.toLowerCase().endsWith(suffix)) return p;
      }
    }
    return null;
  }

  return (
    <div className="cs-prose min-w-0 break-words overflow-x-hidden text-sm leading-relaxed text-ink">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          code({ className, children, ...props }) {
            const raw = String(children ?? "").replace(/\n$/, "");
            const match = /language-([\w-]+)/.exec(className || "");
            const isBlock = Boolean(match) || raw.includes("\n");
            if (isBlock) {
              return <CopyableCodeBlock code={raw} language={match?.[1] ?? "text"} />;
            }
            const matchedPath = onOpenFile ? resolveRepoPath(raw) : null;
            if (matchedPath && onOpenFile) {
              return (
                <button
                  type="button"
                  onClick={() => onOpenFile(matchedPath)}
                  title={`Open ${matchedPath} in editor`}
                  className="mx-0.5 inline-flex items-center gap-1 rounded bg-brand-soft px-1.5 py-0.5 font-mono text-[12px] text-brand hover:underline"
                >
                  <FileCode2 size={11} />
                  {raw}
                </button>
              );
            }
            return (
              <code
                className="rounded bg-surface-alt px-1.5 py-0.5 font-mono text-[12px] text-ink border border-edge/60"
                {...props}
              >
                {children}
              </code>
            );
          },
          pre({ children }) {
            return <>{children}</>;
          },
          table({ children }) {
            return (
              <div className="my-2.5 overflow-x-auto rounded-lg border border-edge">
                <table className="w-full border-collapse text-left text-xs">{children}</table>
              </div>
            );
          },
          thead({ children }) {
            return <thead className="bg-surface-alt text-[11px] uppercase tracking-wide text-muted">{children}</thead>;
          },
          th({ children }) {
            return <th className="border-b border-edge px-3 py-2 font-semibold">{children}</th>;
          },
          td({ children }) {
            return <td className="border-b border-edge/60 px-3 py-2 align-top">{children}</td>;
          },
          h1({ children }) {
            return <h1 className="mt-3 mb-1.5 text-base font-bold text-ink">{children}</h1>;
          },
          h2({ children }) {
            return <h2 className="mt-3 mb-1.5 text-sm font-bold text-ink">{children}</h2>;
          },
          h3({ children }) {
            return <h3 className="mt-2.5 mb-1 text-xs font-bold uppercase tracking-wide text-ink">{children}</h3>;
          },
          ul({ children }) {
            return <ul className="my-1.5 list-disc space-y-1 pl-5">{children}</ul>;
          },
          ol({ children }) {
            return <ol className="my-1.5 list-decimal space-y-1 pl-5">{children}</ol>;
          },
          p({ children }) {
            return <p className="my-1.5 last:mb-0">{children}</p>;
          },
          blockquote({ children }) {
            return (
              <blockquote className="my-2 border-l-2 border-brand pl-3 text-xs text-muted italic">
                {children}
              </blockquote>
            );
          },
          a({ href, children }) {
            return (
              <a
                href={href}
                target="_blank"
                rel="noreferrer"
                className="text-brand underline underline-offset-2 hover:opacity-80"
              >
                {children}
              </a>
            );
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
