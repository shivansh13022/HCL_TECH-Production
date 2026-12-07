import { useEffect, useId, useState } from "react";
import mermaid from "mermaid";
import type { Theme } from "../context/ThemeContext";

export type DiagramMode = "dependency" | "flow";

interface MermaidDiagramProps {
  paths: string[];
  mode: DiagramMode;
  theme: Theme;
}

function safeLabel(value: string): string {
  return value.replace(/["<>{}]/g, "").slice(0, 48) || "file";
}

function definitionFor(mode: DiagramMode, paths: string[]): string {
  if (mode === "flow") {
    return [
      "flowchart LR",
      '  A["Repository"] --> B["Ingestion & Indexing"]',
      '  B --> C["Hybrid Retriever"]',
      '  C --> D["Agent + Tools"]',
      '  D --> E["Grounded Answer"]',
    ].join("\n");
  }

  const sample = paths.slice(0, 18);
  if (sample.length === 0) {
    return 'flowchart LR\n  A["No indexed paths yet"] --> B["Ask a question to populate"]';
  }

  const groups = new Map<string, string[]>();
  for (const path of sample) {
    const parts = path.replace(/^\.?\//, "").split("/");
    const group = parts.length > 1 ? parts[0] : "root";
    const files = groups.get(group) ?? [];
    files.push(parts[parts.length - 1]);
    groups.set(group, files);
  }

  const lines = ["flowchart LR", '  R["Indexed repository"]'];
  Array.from(groups.entries()).forEach(([group, files], groupIndex) => {
    lines.push(`  R --> G${groupIndex}["${safeLabel(group)}/"]`);
    files.slice(0, 5).forEach((file, fileIndex) => {
      lines.push(`  G${groupIndex} --> F${groupIndex}_${fileIndex}["${safeLabel(file)}"]`);
    });
  });
  return lines.join("\n");
}

export function MermaidDiagram({ paths, mode, theme }: MermaidDiagramProps) {
  const rawId = useId();
  const renderId = `codesense-mermaid-${rawId.replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [svg, setSvg] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    mermaid.initialize({
      startOnLoad: false,
      theme: theme === "dark" ? "dark" : "default",
      securityLevel: "strict",
    });

    mermaid
      .render(renderId, definitionFor(mode, paths))
      .then((result) => {
        if (!cancelled) {
          setSvg(result.svg);
          setError(null);
        }
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setSvg("");
          setError(reason instanceof Error ? reason.message : "Diagram render failed");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [mode, paths, renderId, theme]);

  if (error) {
    return <p className="text-xs text-red-500">Diagram unavailable: {error}</p>;
  }
  if (!svg) {
    return <p className="text-xs text-muted">Rendering diagram...</p>;
  }
  return <div className="overflow-auto [&_svg]:mx-auto [&_svg]:max-w-full" dangerouslySetInnerHTML={{ __html: svg }} />;
}
