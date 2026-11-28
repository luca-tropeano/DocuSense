import type {
  AclEntry,
  AdminStats,
  AppConfig,
  AuditEvent,
  ChatMessage,
  ChatScope,
  ChatSession,
  EngineeringBenchmark,
  ErrorEvent,
  EvalCase,
  EvalCompare,
  EvalEvent,
  EvalMetrics,
  EvalRun,
  InjectionScan,
  InjectionSuite,
  ObservabilityMetrics,
  CompareResult,
  DocStatus,
  Document,
  DocumentPreview,
  ExcelResult,
  JobProgress,
  SearchFacets,
  SearchFilters,
  ExtractResult,
  LoginResponse,
  OAuthProvider,
  Project,
  ProjectMember,
  QuizCheck,
  QuizItem,
  Role,
  SavedSearch,
  SearchResult,
  SecurityFinding,
  User,
  UserIdentity,
} from "@/lib/types";

// Nel deploy con Caddy la variabile è impostata a stringa vuota: le chiamate
// restano relative allo stesso origin. Con `||` cadremmo su localhost in produzione.
const configuredApiUrl = process.env.NEXT_PUBLIC_API_URL;
export const API_URL =
  configuredApiUrl === undefined ? "http://localhost:8000" : configuredApiUrl;
export const TOKEN_KEY = "documentsense_token";
export const USER_KEY = "documentsense_user";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

async function readError(response: Response): Promise<string> {
  try {
    const data: unknown = await response.json();
    if (data && typeof data === "object" && "detail" in data) {
      const detail = (data as { detail: unknown }).detail;
      if (typeof detail === "string") return detail;
    }
  } catch {
    // fall through to text response
  }
  try {
    const text = await response.text();
    if (text) return text;
  } catch {
    // ignore
  }
  return `Errore ${response.status} ${response.statusText}`.trim();
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  const isFormData =
    typeof FormData !== "undefined" && options.body instanceof FormData;

  if (options.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, headers });
  } catch {
    throw new Error(
      "Impossibile contattare il server. Controlla la connessione e riprova.",
    );
  }

  if (!response.ok) throw new Error(await readError(response));
  if (response.status === 204) return undefined as T;

  try {
    return (await response.json()) as T;
  } catch {
    throw new Error("Risposta non valida dal server.");
  }
}

export interface ChatStreamHandlers {
  onDelta: (text: string) => void;
  onDone: (message: ChatMessage) => void;
  onError: (message: string) => void;
}

/** Legge gli eventi SSE della chat. EventSource non supporta l'header Authorization. */
export async function streamChatMessage(
  sessionId: string,
  content: string,
  handlers: ChatStreamHandlers,
  scope?: ChatScope,
): Promise<void> {
  const headers = new Headers({ "Content-Type": "application/json" });
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(
      `${API_URL}/api/chat/sessions/${sessionId}/messages/stream`,
      {
        method: "POST",
        headers,
        body: JSON.stringify({ content, ...(scope ?? {}) }),
      },
    );
  } catch {
    throw new Error("Impossibile contattare il server. Controlla la connessione e riprova.");
  }
  if (!response.ok) throw new Error(await readError(response));

  const reader = response.body?.getReader();
  if (!reader) throw new Error("Streaming non supportato dal browser.");

  const decoder = new TextDecoder();
  let buffer = "";
  let receivedDone = false;
  let streamError = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      const lines = frame.split("\n");
      const eventLine = lines.find((line) => line.startsWith("event:"));
      const dataLine = lines.find((line) => line.startsWith("data:"));
      if (!eventLine || !dataLine) continue;
      const event = eventLine.slice(6).trim();
      let data: unknown;
      try {
        data = JSON.parse(dataLine.slice(5).trim());
      } catch {
        continue;
      }
      if (event === "delta" && data && typeof data === "object" && "text" in data) {
        handlers.onDelta(String((data as { text: unknown }).text ?? ""));
      } else if (event === "done") {
        receivedDone = true;
        handlers.onDone(data as ChatMessage);
      } else if (
        event === "error" &&
        data &&
        typeof data === "object" &&
        "message" in data
      ) {
        streamError = String((data as { message: unknown }).message ?? "Errore sconosciuto");
        handlers.onError(streamError);
      }
    }
  }

  if (streamError) throw new Error(streamError);
  if (!receivedDone) throw new Error("Streaming interrotto prima del completamento.");
}

async function fetchBlob(path: string): Promise<Blob> {
  const headers = new Headers();
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { headers });
  } catch {
    throw new Error(
      "Impossibile contattare il server. Controlla la connessione e riprova.",
    );
  }
  if (!response.ok) throw new Error(await readError(response));
  return response.blob();
}

export function renderedUrl(path: string): string {
  const token = getToken();
  const separator = path.includes("?") ? "&" : "?";
  return `${API_URL}${path}${separator}token=${encodeURIComponent(token ?? "")}`;
}

export async function fetchRendered(
  path: string,
): Promise<{ blob: Blob; format: "pdf" | "text" }> {
  const headers = new Headers();
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { headers });
  } catch {
    throw new Error("Impossibile contattare il server. Controlla la connessione e riprova.");
  }
  if (!response.ok) throw new Error(await readError(response));
  const format = response.headers.get("X-Preview-Format") === "text" ? "text" : "pdf";
  return { blob: await response.blob(), format };
}

function jsonBody(value: unknown): string {
  return JSON.stringify(value);
}

export interface MessageResponse {
  message: string;
}

export const api = {
  config: {
    get: () => apiRequest<AppConfig>("/api/config"),
  },
  auth: {
    register: (email: string, password: string, full_name?: string) =>
      apiRequest<User>("/api/auth/register", {
        method: "POST",
        body: jsonBody({ email, password, full_name }),
      }),
    login: (email: string, password: string) =>
      apiRequest<LoginResponse>("/api/auth/login", {
        method: "POST",
        body: jsonBody({ email, password }),
      }),
    me: () => apiRequest<User>("/api/auth/me"),
    oauthProviders: () => apiRequest<OAuthProvider[]>("/api/auth/oauth/providers"),
    changePassword: (currentPassword: string | undefined, newPassword: string) =>
      apiRequest<MessageResponse>("/api/auth/password", {
        method: "POST",
        body: jsonBody({ current_password: currentPassword, new_password: newPassword }),
      }),
    identities: () => apiRequest<UserIdentity[]>("/api/auth/identities"),
    unlinkIdentity: (provider: string) =>
      apiRequest<MessageResponse>(`/api/auth/identities/${provider}`, {
        method: "DELETE",
      }),
  },
  projects: {
    list: () => apiRequest<Project[]>("/api/projects"),
    create: (name: string, description?: string) =>
      apiRequest<Project>("/api/projects", {
        method: "POST",
        body: jsonBody({ name, description: description || null }),
      }),
    get: (id: string) => apiRequest<Project>(`/api/projects/${id}`),
    members: (id: string) =>
      apiRequest<ProjectMember[]>(`/api/projects/${id}/members`),
    addMember: (id: string, email: string) =>
      apiRequest<ProjectMember[]>(`/api/projects/${id}/members`, {
        method: "POST",
        body: jsonBody({ email, role: "member" }),
      }),
    removeMember: (id: string, userId: string) =>
      apiRequest<MessageResponse>(`/api/projects/${id}/members/${userId}`, {
        method: "DELETE",
      }),
    delete: (id: string) =>
      apiRequest<MessageResponse>(`/api/projects/${id}`, { method: "DELETE" }),
  },
  documents: {
    list: () => apiRequest<Document[]>("/api/documents"),
    upload: (file: File, projectId?: string | null, focus?: string | null) => {
      const formData = new FormData();
      formData.append("file", file);
      if (projectId) formData.append("project_id", projectId);
      if (focus?.trim()) formData.append("focus", focus.trim());
      return apiRequest<Document>("/api/documents/upload", {
        method: "POST",
        body: formData,
      });
    },
    get: (id: string) => apiRequest<Document>(`/api/documents/${id}`),
    versions: (id: string) =>
      apiRequest<Document[]>(`/api/documents/${id}/versions`),
    restore: (id: string) =>
      apiRequest<MessageResponse>(`/api/documents/${id}/restore`, {
        method: "POST",
      }),
    rename: (id: string, filename: string) =>
      apiRequest<Document>(`/api/documents/${id}`, {
        method: "PATCH",
        body: jsonBody({ filename }),
      }),
    security: (id: string) =>
      apiRequest<SecurityFinding[]>(`/api/documents/${id}/security`),
    acknowledgeSecurity: (id: string) =>
      apiRequest<MessageResponse>(`/api/documents/${id}/security/acknowledge`, {
        method: "POST",
      }),
    openFile: (id: string) => fetchBlob(`/api/documents/${id}/file`),
    render: (id: string) => fetchRendered(`/api/documents/${id}/render`),
    renderUrl: (id: string) => renderedUrl(`/api/documents/${id}/render`),
    pageUrl: (id: string, page: number) =>
      renderedUrl(`/api/documents/${id}/pages/${page}`),
    preview: (id: string) =>
      apiRequest<DocumentPreview>(`/api/documents/${id}/preview`),
    regenerateSummary: (id: string, focus: string) =>
      apiRequest<MessageResponse>(`/api/documents/${id}/summary/regenerate`, {
        method: "POST",
        body: jsonBody({ focus }),
      }),
    jobs: (id: string) =>
      apiRequest<JobProgress[]>(`/api/documents/${id}/jobs`),
    acl: (id: string) => apiRequest<AclEntry[]>(`/api/documents/${id}/acl`),
    grantAcl: (id: string, email: string, permission: "read" | "write") =>
      apiRequest<AclEntry>(`/api/documents/${id}/acl`, {
        method: "POST",
        body: jsonBody({ email, permission }),
      }),
    revokeAcl: (id: string, userId: string) =>
      apiRequest<MessageResponse>(`/api/documents/${id}/acl/${userId}`, {
        method: "DELETE",
      }),
    delete: (id: string) =>
      apiRequest<MessageResponse>(`/api/documents/${id}`, { method: "DELETE" }),
  },
  jobs: {
    get: (jobId: string) => apiRequest<JobProgress>(`/api/jobs/${jobId}`),
    retry: (jobId: string) =>
      apiRequest<JobProgress>(`/api/jobs/${jobId}/retry`, { method: "POST" }),
    cancel: (jobId: string) =>
      apiRequest<JobProgress>(`/api/jobs/${jobId}/cancel`, { method: "POST" }),
  },
  search: {
    query: (
      query: string,
      limit?: number,
      documentId?: string | null,
      mode: "vector" | "hybrid" | "rerank" = "vector",
      filters?: SearchFilters,
    ) =>
      apiRequest<SearchResult[]>("/api/search", {
        method: "POST",
        body: jsonBody({
          query,
          limit,
          document_id: documentId ?? null,
          mode,
          project_id: filters?.project_id ?? null,
          tags: filters?.tags ?? [],
          date_from: filters?.date_from ?? null,
          date_to: filters?.date_to ?? null,
        }),
      }),
    facets: (filters?: SearchFilters) => {
      const params = new URLSearchParams();
      if (filters?.document_id) params.set("document_id", filters.document_id);
      if (filters?.project_id) params.set("project_id", filters.project_id);
      if (filters?.file_type) params.set("file_type", filters.file_type);
      if (filters?.date_from) params.set("date_from", filters.date_from);
      if (filters?.date_to) params.set("date_to", filters.date_to);
      const suffix = params.toString();
      return apiRequest<SearchFacets>(
        `/api/search/facets${suffix ? `?${suffix}` : ""}`,
      );
    },
  },
  chat: {
    listSessions: () => apiRequest<ChatSession[]>("/api/chat/sessions"),
    createSession: (title?: string, scope?: ChatScope) =>
      apiRequest<ChatSession>("/api/chat/sessions", {
        method: "POST",
        body: jsonBody({
          title,
          document_id: scope?.document_id ?? null,
          tags: scope?.tags ?? [],
        }),
      }),
    deleteSession: (id: string) =>
      apiRequest<MessageResponse>(`/api/chat/sessions/${id}`, {
        method: "DELETE",
      }),
    getMessages: (id: string) =>
      apiRequest<ChatMessage[]>(`/api/chat/sessions/${id}/messages`),
    sendMessage: (id: string, content: string, scope?: ChatScope) =>
      apiRequest<ChatMessage>(`/api/chat/sessions/${id}/messages`, {
        method: "POST",
        body: jsonBody({ content, ...(scope ?? {}) }),
      }),
    feedback: (messageId: string, rating: -1 | 1, comment?: string) =>
      apiRequest<{ id: string; rating: number }>(
        `/api/chat/messages/${messageId}/feedback`,
        { method: "POST", body: jsonBody({ rating, comment: comment ?? null }) },
      ),
  },
  intelligence: {
    compare: (documentIds: string[], question?: string) =>
      apiRequest<CompareResult>("/api/intelligence/compare", {
        method: "POST",
        body: jsonBody({ document_ids: documentIds, question: question || null }),
      }),
    quiz: (
      documentIds: string[],
      count: number,
      kind: "mixed" | "multiple" | "open" | "flashcard",
    ) =>
      apiRequest<{ items: QuizItem[] }>("/api/intelligence/quiz", {
        method: "POST",
        body: jsonBody({ document_ids: documentIds, count, kind }),
      }),
    checkQuiz: (payload: {
      question: string;
      expected_answer: string;
      user_answer: string;
      source: QuizItem["source"];
    }) =>
      apiRequest<QuizCheck>("/api/intelligence/quiz/check", {
        method: "POST",
        body: jsonBody(payload),
      }),
    extract: (documentIds: string[], schemaHint: string) =>
      apiRequest<ExtractResult>("/api/intelligence/extract", {
        method: "POST",
        body: jsonBody({ document_ids: documentIds, schema_hint: schemaHint }),
      }),
    excel: (documentId: string, question: string) =>
      apiRequest<ExcelResult>("/api/intelligence/excel", {
        method: "POST",
        body: jsonBody({ document_id: documentId, question }),
      }),
  },
  eval: {
    metrics: () => apiRequest<EvalMetrics>("/api/eval/metrics"),
    events: (limit = 50) =>
      apiRequest<EvalEvent[]>(`/api/eval/events?limit=${limit}`),
    cases: (groupName?: string) =>
      apiRequest<EvalCase[]>(
        `/api/eval/cases${groupName ? `?group_name=${encodeURIComponent(groupName)}` : ""}`,
      ),
    createCase: (payload: {
      question: string;
      expected_answer?: string | null;
      expected_chunk_ids?: string[];
      document_id?: string | null;
      is_unanswerable?: boolean;
      group_name?: string;
    }) =>
      apiRequest<EvalCase>("/api/eval/cases", {
        method: "POST",
        body: jsonBody(payload),
      }),
    deleteCase: (id: string) =>
      apiRequest<MessageResponse>(`/api/eval/cases/${id}`, { method: "DELETE" }),
    generateCases: (documentId: string, count: number, groupName: string) =>
      apiRequest<JobProgress>("/api/eval/cases/generate", {
        method: "POST",
        body: jsonBody({
          document_id: documentId,
          count,
          group_name: groupName,
        }),
      }),
    runs: (limit = 30) =>
      apiRequest<EvalRun[]>(`/api/eval/runs?limit=${limit}`),
    startRun: (payload: {
      label: string;
      mode: "vector" | "hybrid" | "rerank";
      rerank?: boolean | null;
      top_k: number;
      group_name?: string | null;
    }) =>
      apiRequest<JobProgress>("/api/eval/runs", {
        method: "POST",
        body: jsonBody(payload),
      }),
    compareRuns: (baseline: string, candidate: string) =>
      apiRequest<EvalCompare>(
        `/api/eval/runs/compare?baseline=${encodeURIComponent(baseline)}&candidate=${encodeURIComponent(candidate)}`,
      ),
  },
  audit: {
    events: (limit = 100) =>
      apiRequest<AuditEvent[]>(`/api/audit/events?limit=${limit}`),
    documentEvents: (documentId: string, limit = 100) =>
      apiRequest<AuditEvent[]>(`/api/audit/document/${documentId}?limit=${limit}`),
  },
  security: {
    findings: () => apiRequest<SecurityFinding[]>("/api/security/findings"),
  },
  admin: {
    listUsers: () => apiRequest<User[]>("/api/admin/users"),
    createUser: (payload: {
      email: string;
      password: string;
      full_name?: string;
      role: Role;
    }) =>
      apiRequest<User>("/api/admin/users", {
        method: "POST",
        body: jsonBody(payload),
      }),
    updateUser: (
      id: string,
      payload: { role?: Role; is_active?: boolean; full_name?: string },
    ) =>
      apiRequest<User>(`/api/admin/users/${id}`, {
        method: "PATCH",
        body: jsonBody(payload),
      }),
    deleteUser: (id: string) =>
      apiRequest<MessageResponse>(`/api/admin/users/${id}`, {
        method: "DELETE",
      }),
    stats: () => apiRequest<AdminStats>("/api/admin/stats"),
  },
  engineering: {
    benchmark: (payload: {
      query: string;
      mode: "vector" | "hybrid" | "rerank";
      top_k: number;
      repeats: number;
    }) =>
      apiRequest<EngineeringBenchmark>("/api/performance/benchmark", {
        method: "POST",
        body: jsonBody(payload),
      }),
    scanInjection: (text: string) =>
      apiRequest<InjectionScan>("/api/security/injection/scan", {
        method: "POST",
        body: jsonBody({ text }),
      }),
    injectionSuite: () =>
      apiRequest<InjectionSuite>("/api/security/injection/suite", { method: "POST" }),
    savedSearches: () => apiRequest<SavedSearch[]>("/api/search/saved"),
    saveSearch: (name: string, query: string) =>
      apiRequest<SavedSearch>("/api/search/saved", {
        method: "POST",
        body: jsonBody({ name, query, filters: {} }),
      }),
    deleteSavedSearch: (id: string) =>
      apiRequest<MessageResponse>(`/api/search/saved/${id}`, { method: "DELETE" }),
    branchChat: (sessionId: string, messageId: string) =>
      apiRequest<ChatSession>(`/api/chat/sessions/${sessionId}/branch`, {
        method: "POST",
        body: jsonBody({ message_id: messageId }),
      }),
  },
  observability: {
    metrics: () => apiRequest<ObservabilityMetrics>("/api/observability/metrics"),
    errors: (limit = 50) =>
      apiRequest<ErrorEvent[]>(`/api/observability/errors?limit=${limit}`),
  },
};

export type { DocStatus };
