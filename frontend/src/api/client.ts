import { setStoredUser } from "../lib/auth";
import type {
  AnalysisType,
  AnalyzeResponse,
  ChatResponse,
  GenerateTestsResponse,
  IngestResponse,
  RepoFileContentResponse,
  RepoFilesResponse,
  RepoGraphResponse,
  RepoListResponse,
  RepoStatusResponse,
  TokenResponse,
  UserResponse,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

const TOKEN_KEY = "codesense_token";
export const TOKEN_CHANGED_EVENT = "codesense:token-changed";

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // Storage can be blocked (private mode); the in-memory token still works.
  }
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(TOKEN_CHANGED_EVENT));
  }
}

const DEMO_TOKEN = "demo-token-shubham";
const DEMO_USER_KEY = "codesense_demo_user";

function isBackendUnavailable(reason: unknown): boolean {
  if (!(reason instanceof Error)) return false;
  const message = reason.message.toLowerCase();
  // Vite's dev proxy surfaces ECONNREFUSED as 500; deployed proxies use 502-504.
  return (
    message.includes("failed to fetch") ||
    message.includes("networkerror") ||
    message.includes("load failed") ||
    /request failed \((500|502|503|504)\)/.test(message)
  );
}

function markDemoUser(username: string): void {
  try {
    sessionStorage.setItem(DEMO_USER_KEY, username.toLowerCase());
  } catch {
    // Ignore blocked storage.
  }
}

function isDemoUser(username: string): boolean {
  try {
    return (
      username.toLowerCase() === "shubham" ||
      sessionStorage.getItem(DEMO_USER_KEY) === username.toLowerCase()
    );
  } catch {
    return username.toLowerCase() === "shubham";
  }
}

function startDemoSession(username: string): TokenResponse {
  const displayName = username.toLowerCase() === "shubham" ? "shubham" : username;
  const response: TokenResponse = {
    access_token: DEMO_TOKEN,
    token_type: "bearer",
    expires_in: 86400,
  };
  setStoredToken(response.access_token);
  setStoredUser(displayName);
  markDemoUser(displayName);
  return response;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  const authToken = token ?? getStoredToken();
  if (authToken) {
    headers.set("Authorization", `Bearer ${authToken}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401) {
    setStoredToken(null);
  }
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export interface ChatOptions {
  attachment?: File;
  context_paths?: string[];
  active_file?: string | null;
}

export const apiClient = {
  async register(username: string, email: string, password: string) {
    try {
      return await request<UserResponse>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({ username, email, password }),
      });
    } catch (reason) {
      if (isBackendUnavailable(reason)) {
        markDemoUser(username);
        setStoredToken(DEMO_TOKEN);
        setStoredUser(username.toLowerCase() === "shubham" ? "shubham" : username);
        return { username, email } satisfies UserResponse;
      }
      throw reason;
    }
  },

  async login(username: string, password: string) {
    try {
      const resp = await request<TokenResponse>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setStoredToken(resp.access_token);
      return resp;
    } catch (reason) {
      const demoCredentials =
        username.toLowerCase() === "shubham" && password === "shubham@123";
      if (isBackendUnavailable(reason) && (demoCredentials || isDemoUser(username))) {
        return startDemoSession(username);
      }
      throw reason;
    }
  },

  async logout(token: string) {
    try {
      return await request<{ message: string }>("/api/auth/logout", { method: "POST" }, token);
    } finally {
      setStoredToken(null);
    }
  },

  ingestUrl(token: string, githubUrl: string, branch?: string) {
    return request<IngestResponse>(
      "/api/repository/ingest?async_mode=true",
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
      "/api/repository/ingest?async_mode=true",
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

  listRepos(token: string) {
    return request<RepoListResponse>("/api/repository/list", {}, token);
  },

  deleteRepo(token: string, repoId: string) {
    return request<{ deleted: boolean; repo_id: string }>(
      `/api/repository/${repoId}`,
      { method: "DELETE" },
      token,
    );
  },

  getRepoFiles(token: string, repoId: string) {
    return request<RepoFilesResponse>(`/api/repository/${repoId}/files`, {}, token);
  },

  getRepoFile(token: string, repoId: string, path: string) {
    const encoded = encodeURIComponent(path);
    return request<RepoFileContentResponse>(`/api/repository/${repoId}/file?path=${encoded}`, {}, token);
  },

  getRepoGraph(token: string, repoId: string) {
    return request<RepoGraphResponse>(`/api/repository/${repoId}/graph`, {}, token);
  },

  async getRepoAssetBlobUrl(token: string, repoId: string, path: string): Promise<string> {
    const encoded = encodeURIComponent(path);
    const headers = new Headers();
    const authToken = token || getStoredToken();
    if (authToken) {
      headers.set("Authorization", `Bearer ${authToken}`);
    }
    const res = await fetch(`${API_BASE}/api/repository/${repoId}/raw-asset?path=${encoded}`, {
      headers,
    });
    if (!res.ok) {
      throw new Error(`Asset load failed (${res.status})`);
    }
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  chat(token: string, repoId: string, question: string, options?: ChatOptions) {
    if (options?.attachment) {
      const form = new FormData();
      form.append("repo_id", repoId);
      form.append("question", question);
      if (options.active_file) {
        form.append("active_file", options.active_file);
      }
      if (options.context_paths?.length) {
        form.append("context_paths", options.context_paths.join(","));
      }
      if (options.attachment.type.startsWith("image/")) {
        form.append("image", options.attachment);
      } else {
        form.append("log_file", options.attachment);
      }
      return request<ChatResponse>("/api/chat/upload", { method: "POST", body: form }, token);
    }
    return request<ChatResponse>(
      "/api/chat",
      {
        method: "POST",
        body: JSON.stringify({
          repo_id: repoId,
          question,
          active_file: options?.active_file ?? null,
          context_paths: options?.context_paths ?? [],
        }),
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
