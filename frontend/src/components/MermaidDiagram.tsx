import { useEffect, useId, useState } from "react";
import mermaid from "mermaid";
import type { Theme } from "../context/ThemeContext";
import type { RepoGraphResponse } from "../types/api";

export type DiagramMode = "dependency" | "tree" | "flow";

interface MermaidDiagramProps {
  paths?: string[];
  graph?: RepoGraphResponse | null;
  mode?: DiagramMode;
  definition?: string;
  theme: Theme;
}

function safeLabel(value: string): string {
  return value.replace(/["<>`{}\[\]]/g, "").slice(0, 44) || "node";
}

function definitionFor(
  mode: DiagramMode,
  paths: string[],
  graph?: RepoGraphResponse | null,
): string {
  if (mode === "flow") {
    return [
      "flowchart LR",
      '  A["Repository"] --> B["Ingestion & AST Parsing"]',
      '  B --> C["Qdrant Vector + BM25 Index"]',
      '  C --> D["LangGraph Agent + Tools"]',
      '  D --> E["Grounded Cited Answer"]',
    ].join("\n");
  }

  if (mode === "dependency" && graph && graph.edges.length > 0) {
    const moduleNodes = new Set(
      graph.nodes.filter((n) => n.type === "module" || n.file_path).map((n) => n.id),
    );
    const importEdges = graph.edges.filter(
      (e) => (e.kinds?.includes("imports") || moduleNodes.has(e.source)) && e.source !== e.target,
    );
    const selected = (importEdges.length > 0 ? importEdges : graph.edges).slice(0, 22);
    if (selected.length > 0) {
      const idMap = new Map<string, string>();
      const getId = (name: string) => {
        let existing = idMap.get(name);
        if (!existing) {
          existing = `N${idMap.size}`;
          idMap.set(name, existing);
        }
        return existing;
      };
      const lines = ["flowchart LR"];
      for (const edge of selected) {
        const srcId = getId(edge.source);
        const dstId = getId(edge.target);
        const srcLabel = safeLabel(edge.source.split("/").slice(-2).join("/"));
        const dstLabel = safeLabel(edge.target.split("/").slice(-2).join("/"));
        lines.push(`  ${srcId}["${srcLabel}"] --> ${dstId}["${dstLabel}"]`);
      }
      return lines.join("\n");
    }
  }

  const sample = paths.slice(0, 18);
  if (sample.length === 0) {
    return 'flowchart LR\n  A["No indexed paths yet"] --> B["Ingest a repository to populate"]';
  }

  const groups = new Map<string, string[]>();
  for (const path of sample) {
    const parts = path.replace(/^\.?\//, "").split("/");
    const group = parts.length > 1 ? parts[0] : "root";
    const files = groups.get(group) ?? [];
    files.push(parts[parts.length - 1]);
    groups.set(group, files);
  }

  const lines = ["flowchart LR", '  R["Repository"]'];
  Array.from(groups.entries()).forEach(([group, files], groupIndex) => {
    lines.push(`  R --> G${groupIndex}["${safeLabel(group)}/"]`);
    files.slice(0, 5).forEach((file, fileIndex) => {
      lines.push(`  G${groupIndex} --> F${groupIndex}_${fileIndex}["${safeLabel(file)}"]`);
    });
  });
  return lines.join("\n");
}

export function MermaidDiagram({ paths = [], graph, mode = "dependency", definition, theme }: MermaidDiagramProps) {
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

    const chart = definition?.trim() ? definition : definitionFor(mode, paths, graph);
    mermaid
      .render(renderId, chart)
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
  }, [definition, graph, mode, paths, renderId, theme]);

  if (error) {
    return <p className="text-xs text-red-500">Diagram unavailable: {error}</p>;
  }
  if (!svg) {
    return <p className="text-xs text-muted">Rendering diagram...</p>;
  }
  return <div className="overflow-auto [&_svg]:mx-auto [&_svg]:max-w-full" dangerouslySetInnerHTML={{ __html: svg }} />;
}
