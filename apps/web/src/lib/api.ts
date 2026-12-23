import { getAccessToken } from "@auth0/nextjs-auth0/client";
import { parseSse } from "./sse";

export type AuthMode = "auth0" | "dev";

export type Conversation = { id: string; title: string | null; updated_at: string };
export type Message = { id: string; role: "user" | "assistant"; content: string; created_at: string };
export type MemoryFile = { path: string; title: string; content: string; updated_at: string };
export type MemoryEdit =
  | { op: "add"; path: string; section: string; line: string }
  | { op: "update"; path: string; old: string; new: string }
  | { op: "remove"; path: string; old: string };
export type EditResult = { applied: number; rejected: string[] };
export type Revision = {
  id: string;
  path: string;
  author: "hani" | "user";
  source: string;
  reason: string;
  before: string;
  after: string;
  created_at: string;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly requestId: string | null,
  ) {
    super(message);
  }
}

// The browser goes through this app's /api rewrite to NEXT_PUBLIC_API_URL (see next.config.ts).
const BASE = "/api";
const DEV_NAME_KEY = "hani.devName";

let mode: AuthMode = "dev";
let onSignedOut: () => void = () => {};

/** Called once by the session provider before any request is made. */
export function configureApi(options: { mode: AuthMode; onSignedOut: () => void }) {
  mode = options.mode;
  onSignedOut = options.onSignedOut;
}

export function devName(): string | null {
  return localStorage.getItem(DEV_NAME_KEY);
}

export function setDevName(name: string | null) {
  if (name) localStorage.setItem(DEV_NAME_KEY, name);
  else localStorage.removeItem(DEV_NAME_KEY);
}

/** The development user id the API accepts: [A-Za-z0-9_-], at most 64 characters. */
export function devUserId(name: string): string {
  return name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 64);
}

async function authHeaders(): Promise<Record<string, string>> {
  if (mode === "auth0") {
    try {
      return { Authorization: `Bearer ${await getAccessToken()}` };
    } catch {
      onSignedOut();
      throw new ApiError("Your session has ended. Sign in again.", 401, null);
    }
  }
  const name = devName();
  return name ? { "X-User-Id": devUserId(name) } : {};
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = { ...(await authHeaders()), ...(init.body ? { "Content-Type": "application/json" } : {}) };
  const response = await fetch(`${BASE}${path}`, { ...init, headers });
  if (response.ok) return response;
  if (response.status === 401) onSignedOut();
  const body: unknown = await response.json().catch(() => null);
  const detail =
    body && typeof body === "object" && "detail" in body && typeof body.detail === "string"
      ? body.detail
      : `Request failed (${response.status}).`;
  throw new ApiError(detail, response.status, response.headers.get("X-Request-ID"));
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  return (await request(path, init)).json() as Promise<T>;
}

const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const listConversations = () => json<Conversation[]>("/conversations");
export const createConversation = () => json<{ id: string }>("/conversations", { method: "POST" });
export const listMessages = (id: string) => json<Message[]>(`/conversations/${id}/messages`);
export const deleteConversation = async (id: string) => {
  await request(`/conversations/${id}`, { method: "DELETE" });
};

export const listMemory = () => json<MemoryFile[]>("/memory");
export const editMemory = (edits: MemoryEdit[], reason?: string) =>
  json<EditResult>("/memory/edits", post({ edits, reason }));
export const listRevisions = () => json<Revision[]>("/memory/revisions");
export const revertRevision = async (id: string) => {
  await request(`/memory/revisions/${id}/revert`, { method: "POST" });
};

/** Stream one reply: `onToken` gets each chunk; resolves with the saved message id, or throws ApiError. */
export async function sendMessage(
  conversationId: string,
  text: string,
  onToken: (chunk: string) => void,
): Promise<string> {
  const response = await request(`/conversations/${conversationId}/messages`, post({ text }));
  const requestId = response.headers.get("X-Request-ID");
  if (!response.body) throw new ApiError("The reply did not arrive.", 0, requestId);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    const { events, rest } = parseSse(buffer + value);
    buffer = rest;
    for (const { event, data } of events) {
      if (event === "token") onToken(JSON.parse(data) as string);
      else if (event === "done") return (JSON.parse(data) as { message_id: string }).message_id;
      else if (event === "error") {
        throw new ApiError((JSON.parse(data) as { message: string }).message, 0, requestId);
      }
    }
  }
  throw new ApiError("The reply stopped before it finished.", 0, requestId);
}
