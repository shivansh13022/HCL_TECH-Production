import type {
  AnalysisType,
  AnalyzeResponse,
  ChatResponse,
  GenerateTestsResponse,
  IngestResponse,
  RepoStatusResponse,
  TokenResponse,
  UserResponse,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const apiClient = {
  register(username: string, email: string, password: string) {
    return request<UserResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ username, email, password }),
    });
  },

  login(username: string, password: string) {
    return request<TokenResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
  },

  logout(token: string) {
    return request<{ message: string }>("/api/auth/logout", { method: "POST" }, token);
  },

  ingestUrl(token: string, githubUrl: string, branch?: string) {
    return request<IngestResponse>(
      "/api/repository/ingest",
      {
        method: "POST",
        body: JSON.stringify({ github_url: githubUrl, branch: branch || null }),
      },
      token,
    );
  },

  ingestZip(token: string, file: File) {
    const form = new FormData();
    form.append("file", file);
    return request<IngestResponse>(
      "/api/repository/ingest",
      {
        method: "POST",
        body: form,
      },
      token,
    );
  },

  getRepoStatus(token: string, repoId: string) {
    return request<RepoStatusResponse>(`/api/repository/${repoId}/status`, {}, token);
  },

  chat(token: string, repoId: string, question: string) {
    return request<ChatResponse>(
      "/api/chat",
      {
        method: "POST",
        body: JSON.stringify({ repo_id: repoId, question }),
      },
      token,
    );
  },

  analyze(
    token: string,
    payload: {
      repo_id: string;
      analysis_type: AnalysisType;
      target: string;
      log_snippet?: string;
    },
  ) {
    return request<AnalyzeResponse>(
      "/api/analyze",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token,
    );
  },

  generateTests(
    token: string,
    payload: {
      repo_id: string;
      target_path: string;
      symbol_name?: string;
      framework: string;
    },
  ) {
    return request<GenerateTestsResponse>(
      "/api/generate-tests",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token,
    );
  },
};
