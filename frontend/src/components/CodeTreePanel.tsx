import { useMemo, useState, type RefObject } from "react";
import { ChevronDown, ChevronRight, FileCode2, Folder, MessageSquare, Search } from "lucide-react";
import { buildFileTree, categoryForPath, type TreeNode } from "../lib/artefacts";

interface CodeTreePanelProps {
  paths: string[];
  activeCategory: string | null;
  activeFilePath?: string | null;
  searchInputRef?: RefObject<HTMLInputElement | null>;
  onPreview: (path: string) => void;
  onAsk: (path: string) => void;
}

export function CodeTreePanel({
  paths,
  activeCategory,
  activeFilePath,
  searchInputRef,
  onPreview,
  onAsk,
}: CodeTreePanelProps) {
  const [query, setQuery] = useState("");
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  const visiblePaths = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return paths.filter((path) => {
      if (needle && !path.toLowerCase().includes(needle)) return false;
      if (activeCategory && categoryForPath(path) !== activeCategory) return false;
      return true;
    });
  }, [paths, query, activeCategory]);

  const tree = useMemo(() => buildFileTree(visiblePaths), [visiblePaths]);

  function renderNodes(nodes: TreeNode[], depth = 0) {
    return nodes.map((node) => {
      if (node.kind === "folder") {
        const isOpen = !collapsed[node.path];
        return (
          <li key={node.path}>
            <button
              type="button"
              onClick={() => setCollapsed((current) => ({ ...current, [node.path]: isOpen }))}
              className="flex w-full items-center gap-1.5 rounded px-1.5 py-1 text-left text-xs text-ink hover:bg-surface-alt"
              style={{ paddingLeft: `${6 + depth * 12}px` }}
            >
              {isOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
              <Folder size={12} className="text-brand" />
              <span className="truncate">{node.name}</span>
            </button>
            {isOpen && <ul>{renderNodes(node.children, depth + 1)}</ul>}
          </li>
        );
      }

      const isActive = activeFilePath === node.path;
      return (
        <li key={node.path}>
          <div
            className={`group flex items-center gap-1 rounded px-1.5 py-1 transition ${
              isActive ? "bg-brand-soft text-brand" : "hover:bg-surface-alt"
            }`}
            style={{ paddingLeft: `${6 + depth * 12}px` }}
          >
            <FileCode2 size={12} className={`shrink-0 ${isActive ? "text-brand" : "text-muted"}`} />
            <button
              type="button"
              onClick={() => onPreview(node.path)}
              title={`Open ${node.path} in Code Viewer`}
              className={`min-w-0 flex-1 truncate text-left font-mono text-xs ${
                isActive ? "font-semibold text-brand" : "text-ink hover:text-brand"
              }`}
            >
              {node.name}
            </button>
            <button
              type="button"
              onClick={() => onAsk(node.path)}
              title={`Ask about ${node.path}`}
              aria-label={`Ask about ${node.path}`}
              className="rounded p-0.5 text-muted opacity-70 hover:bg-brand-soft hover:text-brand group-hover:opacity-100"
            >
              <MessageSquare size={13} />
            </button>
          </div>
        </li>
      );
    });
  }

  return (
    <aside className="flex h-full min-h-0 flex-col rounded-xl border border-edge bg-surface">
      <div className="border-b border-edge p-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-ink">Code Structure</h2>
          <span className="cs-badge">{visiblePaths.length} files</span>
        </div>
        <p className="mt-1 text-xs text-muted">Click a file to preview, or ask directly from here.</p>
        <div className="relative mt-3">
          <Search size={14} className="absolute left-2.5 top-2.5 text-muted" />
          <input
            ref={searchInputRef}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search files... (press /)"
            aria-label="Search files"
            className="cs-input pl-8"
          />
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto p-2">
        {visiblePaths.length === 0 ? (
          <p className="px-2 py-6 text-center text-xs text-muted">
            No paths captured yet. Ask a question or run an insight to populate the tree.
          </p>
        ) : (
          <ul>{renderNodes(tree)}</ul>
        )}
      </div>
    </aside>
  );
}
