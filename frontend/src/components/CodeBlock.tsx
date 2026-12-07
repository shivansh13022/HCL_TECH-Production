import { useMemo, useState } from "react";
import Prism from "prismjs";
import "prismjs/components/prism-javascript";
import "prismjs/components/prism-typescript";
import "prismjs/components/prism-python";
import "prismjs/components/prism-sql";
import "prismjs/components/prism-yaml";
import "prismjs/components/prism-json";
import "prismjs/components/prism-bash";
import { Check, Copy } from "lucide-react";

const GRAMMAR_ALIASES: Record<string, string> = {
  py: "python",
  js: "javascript",
  jsx: "javascript",
  ts: "typescript",
  tsx: "typescript",
  sql: "sql",
  yml: "yaml",
  yaml: "yaml",
  json: "json",
  sh: "bash",
  bash: "bash",
  shell: "bash",
  html: "markup",
  xml: "markup",
  md: "markdown",
};

function languageOf(source: string): string {
  const value = source.trim().toLowerCase().replace(/^\./, "");
  if (GRAMMAR_ALIASES[value]) return GRAMMAR_ALIASES[value];
  if (Prism.languages[value]) return value;
  return "text";
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => {
    const map: Record<string, string> = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    };
    return map[char];
  });
}

interface CodeBlockProps {
  code: string;
  language?: string;
  showCopy?: boolean;
}

export function CodeBlock({ code, language, showCopy = true }: CodeBlockProps) {
  const [copied, setCopied] = useState(false);
  const resolved = languageOf(language ?? "");
  const html = useMemo(() => {
    const grammar = Prism.languages[resolved];
    return grammar ? Prism.highlight(code, grammar, resolved) : escapeHtml(code);
  }, [code, resolved]);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1400);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="relative">
      {showCopy && (
        <button
          type="button"
          onClick={handleCopy}
          title="Copy code"
          className="absolute right-2 top-2 z-10 inline-flex items-center gap-1 rounded border border-edge bg-surface px-2 py-1 text-xs text-muted hover:text-ink"
        >
          {copied ? <Check size={12} /> : <Copy size={12} />}
          {copied ? "Copied" : "Copy"}
        </button>
      )}
      <pre className="code-block">
        <code className={`language-${resolved}`} dangerouslySetInnerHTML={{ __html: html }} />
      </pre>
    </div>
  );
}
