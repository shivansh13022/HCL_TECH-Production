import type { RepoStatusResponse } from "../types/api";

export interface ArtefactCategory {
  id: string;
  label: string;
  short: string;
  extensions: string[];
  artefactKeys: string[];
}

export const ARTEFACT_CATEGORIES: ArtefactCategory[] = [
  {
    id: "source",
    label: "Source code",
    short: "Code",
    extensions: [".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".cpp", ".cs", ".php"],
    artefactKeys: ["code", "source", "source_code"],
  },
  {
    id: "docs",
    label: "Documentation & config",
    short: "Docs",
    extensions: [".md", ".txt", ".rst", ".yaml", ".yml", ".toml", ".ini", ".json"],
    artefactKeys: ["docs", "documentation", "doc", "config"],
  },
  {
    id: "pdf",
    label: "PDF documents",
    short: "PDF",
    extensions: [".pdf"],
    artefactKeys: ["pdf"],
  },
  {
    id: "images",
    label: "Images & diagrams",
    short: "Visual",
    extensions: [".png", ".jpg", ".jpeg", ".svg", ".webp"],
    artefactKeys: ["image", "images", "diagram", "visual"],
  },
  {
    id: "api",
    label: "API specifications",
    short: "API",
    extensions: [".json", ".yaml", ".yml"],
    artefactKeys: ["api", "api_spec", "openapi", "swagger"],
  },
  {
    id: "schemas",
    label: "Database schemas",
    short: "SQL",
    extensions: [".sql"],
    artefactKeys: ["sql", "schema", "database", "db_schema"],
  },
  {
    id: "logs",
    label: "Application logs",
    short: "Logs",
    extensions: [".log", ".txt", ".json"],
    artefactKeys: ["log", "logs"],
  },
  {
    id: "tests",
    label: "Test reports",
    short: "Tests",
    extensions: [".xml", ".html", ".json"],
    artefactKeys: ["test_report", "test", "tests"],
  },
];

export function categoryForPath(path: string): string | null {
  const lower = path.toLowerCase();
  const ext = lower.slice(lower.lastIndexOf("."));
  if (/(openapi|swagger)/.test(lower)) return "api";
  if (/(log|logs)/.test(lower) && [".log", ".txt", ".json"].includes(ext)) return "logs";
  if (/(test|report|junit|coverage)/.test(lower) && [".xml", ".html", ".json"].includes(ext)) {
    return "tests";
  }
  return ARTEFACT_CATEGORIES.find((category) => category.extensions.includes(ext))?.id ?? null;
}

export function countsFromStatus(
  status: RepoStatusResponse | null,
  paths: string[] = [],
): Record<string, number> {
  const counts: Record<string, number> = Object.fromEntries(
    ARTEFACT_CATEGORIES.map((category) => [category.id, 0]),
  );

  for (const [key, value] of Object.entries(status?.artefact_counts ?? {})) {
    const normalized = key.toLowerCase();
    const category = ARTEFACT_CATEGORIES.find((item) =>
      item.artefactKeys.some((candidate) => normalized.includes(candidate)),
    );
    if (category) {
      counts[category.id] += Number(value) || 0;
    }
  }

  const hasStatusCounts = Object.values(status?.artefact_counts ?? {}).some((v) => Number(v) > 0);
  if (!hasStatusCounts) {
    for (const path of paths) {
      const categoryId = categoryForPath(path);
      if (categoryId) {
        counts[categoryId] += 1;
      }
    }
  }
  return counts;
}

export interface TreeNode {
  name: string;
  path: string;
  kind: "folder" | "file";
  children: TreeNode[];
}

export function buildFileTree(paths: string[]): TreeNode[] {
  const root: TreeNode[] = [];

  for (const rawPath of Array.from(new Set(paths.filter(Boolean))).sort()) {
    const parts = rawPath.replace(/^\.?\//, "").split("/");
    let level = root;
    let currentPath = "";

    parts.forEach((part, index) => {
      currentPath = currentPath ? `${currentPath}/${part}` : part;
      const isFile = index === parts.length - 1;
      let node = level.find((item) => item.name === part && item.kind === (isFile ? "file" : "folder"));
      if (!node) {
        node = { name: part, path: currentPath, kind: isFile ? "file" : "folder", children: [] };
        level.push(node);
      }
      level = node.children;
    });
  }

  return root;
}
