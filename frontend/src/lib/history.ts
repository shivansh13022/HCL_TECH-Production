import type { ChatResponse, RepoStatus } from "../types/api";
import { getStoredUser } from "./auth";

const HISTORY_PREFIX = "codesense_history:";
const MAX_MESSAGES = 100;
const DEMO_REPO_ID = "demo-paperless-ngx";
const DEMO_SEED_KEY = "codesense_demo_seeded:shubham";

export interface SavedRepo {
  repoId: string;
  source: string;
  branchOrCommit: string;
  status: RepoStatus;
  updatedAt: string;
}

export interface SavedChatMessage {
  id: string;
  role: "user" | "assistant" | "error";
  text: string;
  response?: ChatResponse;
  createdAt: string;
}

interface UserHistory {
  repos: SavedRepo[];
  chats: Record<string, SavedChatMessage[]>;
}

function keyFor(username?: string): string {
  return `${HISTORY_PREFIX}${username || getStoredUser() || "anonymous"}`;
}

function emptyHistory(): UserHistory {
  return { repos: [], chats: {} };
}

function readHistory(username?: string): UserHistory {
  try {
    const raw = localStorage.getItem(keyFor(username));
    if (!raw) return emptyHistory();
    const parsed = JSON.parse(raw) as Partial<UserHistory>;
    return {
      repos: Array.isArray(parsed.repos) ? parsed.repos : [],
      chats: parsed.chats && typeof parsed.chats === "object" ? parsed.chats : {},
    };
  } catch {
    return emptyHistory();
  }
}

function writeHistory(history: UserHistory, username?: string): void {
  try {
    localStorage.setItem(keyFor(username), JSON.stringify(history));
  } catch {
    // Storage may be unavailable; history is best-effort.
  }
}

function ensureDemoSeed(username?: string): void {
  const resolved = (username || getStoredUser() || "").toLowerCase();
  if (resolved !== "shubham") return;

  try {
    if (localStorage.getItem(DEMO_SEED_KEY)) return;
    const history = readHistory(username);
    if (history.repos.length > 0) {
      localStorage.setItem(DEMO_SEED_KEY, "1");
      return;
    }

    history.repos.push({
      repoId: DEMO_REPO_ID,
      source: "https://github.com/paperless-ngx/paperless-ngx",
      branchOrCommit: "main",
      status: "ready",
      updatedAt: new Date().toISOString(),
    });

    const answer =
      "Paperless-ngx consumes uploaded documents through its consumer pipeline, extracts metadata, and stores them with tags and correspondents. The entry point is src/documents/consumer.py.";
    history.chats[DEMO_REPO_ID] = [
      {
        id: "demo-q-1",
        role: "user",
        text: "What does the document ingest pipeline do?",
        createdAt: "2026-12-07T09:00:00.000Z",
      },
      {
        id: "demo-a-1",
        role: "assistant",
        text: answer,
        response: {
          answer,
          citations: [
            {
              file_path: "src/documents/consumer.py",
              start_line: 1,
              end_line: 40,
              modality: "code",
              snippet: "class DocumentConsumer:\n    def run(self, ...):\n        ...",
            },
          ],
          tool_trace: [
            {
              tool_name: "ASTLookup",
              input_summary: "DocumentConsumer",
              output_summary: "src/documents/consumer.py:1-40",
            },
          ],
          insufficient_evidence: false,
          confidence: 0.93,
        },
        createdAt: "2026-12-07T09:00:05.000Z",
      },
    ];

    writeHistory(history, username);
    localStorage.setItem(DEMO_SEED_KEY, "1");
  } catch {
    // Best-effort demo seed; ignore blocked storage.
  }
}

export function createMessageId(prefix = "m"): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export function listSavedRepos(username?: string): SavedRepo[] {
  ensureDemoSeed(username);
  return readHistory(username).repos.sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
}

export function saveRepo(
  repo: Omit<SavedRepo, "updatedAt"> & { updatedAt?: string },
  username?: string,
): void {
  const history = readHistory(username);
  const record: SavedRepo = { ...repo, updatedAt: repo.updatedAt ?? new Date().toISOString() };
  const index = history.repos.findIndex((item) => item.repoId === repo.repoId);
  if (index >= 0) {
    history.repos[index] = { ...history.repos[index], ...record };
  } else {
    history.repos.unshift(record);
  }
  writeHistory(history, username);
}

export function updateRepoStatus(
  repoId: string,
  status: RepoStatus,
  username?: string,
): void {
  const history = readHistory(username);
  const index = history.repos.findIndex((item) => item.repoId === repoId);
  if (index >= 0) {
    history.repos[index] = {
      ...history.repos[index],
      status,
      updatedAt: new Date().toISOString(),
    };
    writeHistory(history, username);
  }
}

export function getChatMessages(repoId: string, username?: string): SavedChatMessage[] {
  ensureDemoSeed(username);
  return readHistory(username).chats[repoId] ?? [];
}

export function appendChatMessage(
  repoId: string,
  message: Omit<SavedChatMessage, "createdAt"> & { createdAt?: string },
  username?: string,
): void {
  const history = readHistory(username);
  const record: SavedChatMessage = {
    ...message,
    createdAt: message.createdAt ?? new Date().toISOString(),
  };
  const existing = history.chats[repoId] ?? [];
  history.chats[repoId] = [...existing, record].slice(-MAX_MESSAGES);
  writeHistory(history, username);
}

export function clearChatMessages(repoId: string, username?: string): void {
  const history = readHistory(username);
  delete history.chats[repoId];
  writeHistory(history, username);
}

export function deleteSavedRepo(repoId: string, username?: string): void {
  const history = readHistory(username);
  history.repos = history.repos.filter((item) => item.repoId !== repoId);
  delete history.chats[repoId];
  writeHistory(history, username);
}

export function deleteChatMessage(repoId: string, messageId: string, username?: string): void {
  const history = readHistory(username);
  const existing = history.chats[repoId];
  if (!existing) return;
  history.chats[repoId] = existing.filter((m) => m.id !== messageId);
  writeHistory(history, username);
}
