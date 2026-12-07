export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface UserResponse {
  username: string;
  email: string;
}

export type RepoStatus = "queued" | "cloning" | "parsing" | "indexing" | "ready" | "failed";

export interface IngestResponse {
  repo_id: string;
  status: RepoStatus;
  message: string;
}

export interface RepoStatusResponse {
  repo_id: string;
  source: string;
  branch_or_commit: string;
  status: RepoStatus;
  files_processed: number;
  files_skipped: number;
  total_files?: number;
  progress_percent?: number;
  current_stage?: string;
  chunk_count?: number;
  unsupported_files: string[];
  errors: string[];
  artefact_counts: Record<string, number>;
  enrichment_status?: string;
  enrichment_remaining?: number;
}

export interface RepoListResponse {
  repos: RepoStatusResponse[];
}

export interface RepoFileEntry {
  path: string;
  category: string;
  size_bytes: number;
}

export interface RepoFilesResponse {
  repo_id: string;
  total: number;
  files: RepoFileEntry[];
}

export interface RepoFileContentResponse {
  path: string;
  content: string;
  total_lines: number;
  truncated: boolean;
  language: string;
}

export interface RepoGraphNode {
  id: string;
  type?: string;
  file_path?: string;
}

export interface RepoGraphEdge {
  source: string;
  target: string;
  kinds?: string[];
}

export interface RepoGraphResponse {
  repo_id: string;
  nodes: RepoGraphNode[];
  edges: RepoGraphEdge[];
}

export interface Citation {
  file_path: string;
  start_line?: number | null;
  end_line?: number | null;
  modality: string;
  snippet: string;
  page_or_asset?: string | null;
}

export interface ToolTrace {
  tool_name: string;
  input_summary: string;
  output_summary: string;
}

export interface RelatedLink {
  label: string;
  file_path: string;
  kind: "file" | "dependency" | "diagram" | string;
}

export interface ChatResponse {
  answer: string;
  citations: Citation[];
  tool_trace: ToolTrace[];
  insufficient_evidence: boolean;
  confidence: number;
  mermaid_diagram?: string | null;
  related_links?: RelatedLink[];
  visual_artifacts?: Citation[];
}

export type AnalysisType =
  | "architecture_consistency"
  | "log_rca"
  | "security"
  | "impact_analysis"
  | "flow_explanation";

export interface Finding {
  title: string;
  severity: string;
  description: string;
  citations: Citation[];
}

export interface AnalyzeResponse {
  analysis_type: AnalysisType;
  summary: string;
  findings: Finding[];
  citations: Citation[];
  tool_trace: ToolTrace[];
}

export interface GenerateTestsResponse {
  target_path: string;
  symbol_name?: string | null;
  framework: string;
  explanation: string;
  test_code: string;
  citations: Citation[];
  review_notice: string;
}
