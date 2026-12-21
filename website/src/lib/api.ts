/** Authenticated REST client for the Dataloom Companion Website. */

import type {
  AuthTokenResponse,
  ExportFormat,
  HealthResponse,
  ResearchHistoryEntry,
  SavedWorkbookMeta,
  TemplateRecord,
  UserProfile,
  WorkbookPreviewResponse,
} from "./types";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const TOKEN_KEY = "dataloom_web_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearStoredToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  requireAuth = true
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  const token = getStoredToken();
  if (requireAuth && token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore non-JSON errors
    }
    throw new Error(detail);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const webApi = {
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

  updateProfile: (patch: { display_name?: string; retention_days?: number }) =>
    apiFetch<UserProfile>("/api/v1/me", {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  deleteAccount: () =>
    apiFetch<{ status: string; summary: Record<string, number> }>("/api/v1/me", {
      method: "DELETE",
    }),

  // Saved Excel Workbooks
  listWorkbooks: () => apiFetch<SavedWorkbookMeta[]>("/api/v1/workbooks"),

  getWorkbookPreview: (id: string) =>
    apiFetch<WorkbookPreviewResponse>(`/api/v1/workbooks/${id}`),

  renameWorkbook: (id: string, patch: { name?: string; filename?: string }) =>
    apiFetch<SavedWorkbookMeta>(`/api/v1/workbooks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  deleteWorkbook: (id: string) =>
    apiFetch<void>(`/api/v1/workbooks/${id}`, { method: "DELETE" }),

  async downloadWorkbook(id: string, format: ExportFormat, fallbackName: string): Promise<void> {
    const token = getStoredToken();
    const response = await fetch(
      `${API_BASE_URL}/api/v1/workbooks/${id}/download?format=${format}`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      }
    );
    if (!response.ok) {
      throw new Error(`Download failed (${response.status})`);
    }
    const blob = await response.blob();
    const disp = response.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="([^"]+)"/i);
    const filename = match?.[1] || `${fallbackName.replace(/\.xlsx$/i, "")}.${format}`;

    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  },

  // Research History
  listHistory: () => apiFetch<ResearchHistoryEntry[]>("/api/v1/research/history"),

  deleteHistory: (id: string) =>
    apiFetch<void>(`/api/v1/research/history/${id}`, { method: "DELETE" }),

  // Optional Templates
  listTemplates: () => apiFetch<TemplateRecord[]>("/api/v1/templates"),

  createTemplate: (payload: {
    name: string;
    description?: string;
    objective_template: string;
    schema_def?: Record<string, unknown>;
  }) =>
    apiFetch<TemplateRecord>("/api/v1/templates", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateTemplate: (
    id: string,
    payload: {
      name?: string;
      description?: string;
      objective_template?: string;
      schema_def?: Record<string, unknown>;
    }
  ) =>
    apiFetch<TemplateRecord>(`/api/v1/templates/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteTemplate: (id: string) =>
    apiFetch<void>(`/api/v1/templates/${id}`, { method: "DELETE" }),
};
