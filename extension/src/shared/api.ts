/** Typed HTTP client communicating securely with the Dataloom FastAPI backend. */

import type {
  AuthTokenResponse,
  DatasetSchema,
  ExportFormat,
  ExtractedRecord,
  HealthResponse,
  PageSnapshot,
  SavedWorkbookMeta,
  StepResearchResponse,
  TaskLimits,
  TaskSessionState,
  UserProfile,
} from "./types";

export const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

const STORAGE_KEYS = {
  apiBaseUrl: "dataloom_api_base_url",
  accessToken: "dataloom_access_token",
  user: "dataloom_user",
} as const;

export interface StoredSession {
  apiBaseUrl: string;
  accessToken: string | null;
  user: UserProfile | null;
}

export async function getStoredSession(): Promise<StoredSession> {
  const result = await chrome.storage.local.get([
    STORAGE_KEYS.apiBaseUrl,
    STORAGE_KEYS.accessToken,
    STORAGE_KEYS.user,
  ]);
  return {
    apiBaseUrl:
      (result[STORAGE_KEYS.apiBaseUrl] as string | undefined)?.replace(/\/+$/, "") ||
      DEFAULT_API_BASE_URL,
    accessToken: (result[STORAGE_KEYS.accessToken] as string | undefined) || null,
    user: (result[STORAGE_KEYS.user] as UserProfile | undefined) || null,
  };
}

export async function saveApiBaseUrl(url: string): Promise<string> {
  const normalized = url.trim().replace(/\/+$/, "") || DEFAULT_API_BASE_URL;
  await chrome.storage.local.set({ [STORAGE_KEYS.apiBaseUrl]: normalized });
  return normalized;
}

export async function saveAuthSession(auth: AuthTokenResponse): Promise<void> {
  await chrome.storage.local.set({
    [STORAGE_KEYS.accessToken]: auth.access_token,
    [STORAGE_KEYS.user]: auth.user,
  });
}

export async function clearAuthSession(): Promise<void> {
  await chrome.storage.local.remove([STORAGE_KEYS.accessToken, STORAGE_KEYS.user]);
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  requireAuth = true
): Promise<T> {
  const session = await getStoredSession();
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (requireAuth && session.accessToken) {
    headers.set("Authorization", `Bearer ${session.accessToken}`);
  }

  const response = await fetch(`${session.apiBaseUrl}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (errBody.detail) detail = errBody.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => apiFetch<HealthResponse>("/health", { method: "GET" }, false),

  signup: (email: string, password: string, displayName?: string) =>
    apiFetch<AuthTokenResponse>(
      "/api/v1/auth/signup",
      {
        method: "POST",
        body: JSON.stringify({
          email,
          password,
          display_name: displayName?.trim() || undefined,
        }),
      },
      false
    ),

  login: (email: string, password: string) =>
    apiFetch<AuthTokenResponse>(
      "/api/v1/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, password }),
      },
      false
    ),

  me: () => apiFetch<{ user_id: string; email: string; profile: UserProfile }>("/api/v1/me"),

  listWorkbooks: () => apiFetch<SavedWorkbookMeta[]>("/api/v1/workbooks"),

  planResearch: (
    objective: string,
    initialPage: PageSnapshot,
    continueWorkbookId?: string | null
  ) =>
    apiFetch<TaskSessionState>("/api/v1/research/plan", {
      method: "POST",
      body: JSON.stringify({
        objective,
        initial_page: initialPage,
        continue_workbook_id: continueWorkbookId || null,
      }),
    }),

  updateConfig: (taskId: string, schemaDef: DatasetSchema, limits?: TaskLimits) =>
    apiFetch<TaskSessionState>(`/api/v1/research/${taskId}/config`, {
      method: "PATCH",
      body: JSON.stringify(
        limits ? { schema_def: schemaDef, limits } : { schema_def: schemaDef }
      ),
    }),

  startTask: (taskId: string) =>
    apiFetch<StepResearchResponse>(`/api/v1/research/${taskId}/start`, {
      method: "POST",
    }),

  submitStep: (
    taskId: string,
    payload: { page?: PageSnapshot; page_error?: string; failed_url?: string }
  ) =>
    apiFetch<StepResearchResponse>(`/api/v1/research/${taskId}/step`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  pauseTask: (taskId: string) =>
    apiFetch<TaskSessionState>(`/api/v1/research/${taskId}/pause`, { method: "POST" }),

  resumeTask: (taskId: string) =>
    apiFetch<StepResearchResponse>(`/api/v1/research/${taskId}/resume`, {
      method: "POST",
    }),

  stopTask: (taskId: string) =>
    apiFetch<TaskSessionState>(`/api/v1/research/${taskId}/stop`, { method: "POST" }),

  retryFailed: (taskId: string) =>
    apiFetch<StepResearchResponse>(`/api/v1/research/${taskId}/retry-failed`, {
      method: "POST",
    }),

  getTask: (taskId: string) => apiFetch<TaskSessionState>(`/api/v1/research/${taskId}`),

  updateRecord: (taskId: string, recordId: string, data: Record<string, unknown>) =>
    apiFetch<ExtractedRecord>(`/api/v1/research/${taskId}/records/${recordId}`, {
      method: "PATCH",
      body: JSON.stringify({ data }),
    }),

  deleteRecord: (taskId: string, recordId: string) =>
    apiFetch<void>(`/api/v1/research/${taskId}/records/${recordId}`, {
      method: "DELETE",
    }),

  async fetchExportBytes(
    taskId: string,
    format: ExportFormat,
    filename: string,
    saveToAccount: boolean
  ): Promise<{ bytes: ArrayBuffer; contentType: string; filename: string; workbookId: string | null }> {
    const session = await getStoredSession();
    const params = new URLSearchParams({
      format,
      save_to_account: String(saveToAccount),
    });
    if (filename.trim()) {
      params.set("filename", filename.trim());
    }

    const response = await fetch(
      `${session.apiBaseUrl}/api/v1/research/${taskId}/export?${params.toString()}`,
      {
        headers: session.accessToken
          ? { Authorization: `Bearer ${session.accessToken}` }
          : undefined,
      }
    );

    if (!response.ok) {
      throw new Error(`Export failed (${response.status})`);
    }

    const disp = response.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="([^"]+)"/i);
    const resolvedFilename = match?.[1] || filename || `Dataloom_Export.${format}`;
    const workbookId = response.headers.get("X-Dataloom-Workbook-Id");

    return {
      bytes: await response.arrayBuffer(),
      contentType:
        response.headers.get("Content-Type") || "application/octet-stream",
      filename: resolvedFilename,
      workbookId,
    };
  },
};

