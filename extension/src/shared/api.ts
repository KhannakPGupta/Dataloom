/** Typed HTTP client communicating with the stateless Dataloom FastAPI backend. */

import type {
  DatasetSchema,
  ExportFormat,
  ExtractedRecord,
  HealthResponse,
  PageSnapshot,
  StepBatchItem,
  StepResearchResponse,
  TaskLimits,
  TaskSessionState,
} from "./types";

const ENV_API_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim().replace(/\/+$/, "") || "";

export const DEFAULT_API_BASE_URL = ENV_API_BASE_URL || "http://127.0.0.1:8000";

const STORAGE_KEYS = {
  apiBaseUrl: "dataloom_api_base_url",
  userGeminiKey: "dataloom_user_gemini_key",
} as const;

export interface ExtensionSettings {
  apiBaseUrl: string;
  userGeminiKey: string;
}

export async function getExtensionSettings(): Promise<ExtensionSettings> {
  const result = await chrome.storage.local.get([
    STORAGE_KEYS.apiBaseUrl,
    STORAGE_KEYS.userGeminiKey,
  ]);
  return {
    apiBaseUrl:
      (result[STORAGE_KEYS.apiBaseUrl] as string | undefined)?.replace(/\/+$/, "") ||
      DEFAULT_API_BASE_URL,
    userGeminiKey:
      ((result[STORAGE_KEYS.userGeminiKey] as string | undefined) || "").trim(),
  };
}

export async function saveExtensionSettings(
  patch: Partial<ExtensionSettings>
): Promise<ExtensionSettings> {
  const current = await getExtensionSettings();
  const next: ExtensionSettings = {
    apiBaseUrl:
      patch.apiBaseUrl !== undefined
        ? patch.apiBaseUrl.trim().replace(/\/+$/, "") || DEFAULT_API_BASE_URL
        : current.apiBaseUrl,
    userGeminiKey:
      patch.userGeminiKey !== undefined
        ? patch.userGeminiKey.trim()
        : current.userGeminiKey,
  };
  await chrome.storage.local.set({
    [STORAGE_KEYS.apiBaseUrl]: next.apiBaseUrl,
    [STORAGE_KEYS.userGeminiKey]: next.userGeminiKey,
  });
  return next;
}

async function sleepMs(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  includeCustomKey = false,
  timeoutMs = 50_000,
  maxRetries = 2
): Promise<T> {
  const settings = await getExtensionSettings();
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (includeCustomKey && settings.userGeminiKey) {
    headers.set("X-User-Gemini-Key", settings.userGeminiKey);
  }

  let lastError: Error | null = null;

  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    let response: Response;
    try {
      response = await fetch(`${settings.apiBaseUrl}${path}`, {
        ...options,
        headers,
        signal: controller.signal,
      });
    } catch (err) {
      clearTimeout(timer);
      const isAbort = err instanceof DOMException && err.name === "AbortError";
      lastError = isAbort
        ? new Error("Request timed out waiting for AI backend. Click Resume or Stop.")
        : err instanceof Error
        ? err
        : new Error("Network error communicating with AI backend.");
      if (attempt < maxRetries) {
        await sleepMs(1500 * (attempt + 1));
        continue;
      }
      throw lastError;
    } finally {
      clearTimeout(timer);
    }

    // Retry transient Render cold-starts / gateway blips (502, 503, 504)
    if (
      (response.status === 502 || response.status === 503 || response.status === 504) &&
      attempt < maxRetries
    ) {
      await sleepMs(2000 * (attempt + 1));
      continue;
    }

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

  throw lastError || new Error("Request failed after retries.");
}

export const api = {
  health: () => apiFetch<HealthResponse>("/health", { method: "GET" }),

  planResearch: (objective: string, initialPage: PageSnapshot) =>
    apiFetch<TaskSessionState>(
      "/api/v1/research/plan",
      {
        method: "POST",
        body: JSON.stringify({
          objective,
          initial_page: initialPage,
          supports_batch: true,
          batch_size: 12,
        }),
      },
      true
    ),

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
    payload: {
      page?: PageSnapshot;
      requested_url?: string;
      page_error?: string;
      failed_url?: string;
    }
  ) =>
    apiFetch<StepResearchResponse>(`/api/v1/research/${taskId}/step`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  submitStepBatch: (taskId: string, items: StepBatchItem[]) =>
    apiFetch<StepResearchResponse>(`/api/v1/research/${taskId}/step-batch`, {
      method: "POST",
      body: JSON.stringify({ items }),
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

  clearTask: (taskId: string) =>
    apiFetch<void>(`/api/v1/research/${taskId}`, { method: "DELETE" }),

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
    autoForget = false,
    includeImages = false
  ): Promise<{ bytes: ArrayBuffer; contentType: string; filename: string }> {
    const settings = await getExtensionSettings();
    const params = new URLSearchParams({
      format,
      auto_forget: String(autoForget),
      include_images: String(includeImages),
    });
    if (filename.trim()) {
      params.set("filename", filename.trim());
    }

    const response = await fetch(
      `${settings.apiBaseUrl}/api/v1/research/${taskId}/export?${params.toString()}`
    );

    if (!response.ok) {
      throw new Error(`Export failed (${response.status})`);
    }

    const disp = response.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="([^"]+)"/i);
    const resolvedFilename = match?.[1] || filename || `Dataloom_Export.${format}`;

    return {
      bytes: await response.arrayBuffer(),
      contentType:
        response.headers.get("Content-Type") || "application/octet-stream",
      filename: resolvedFilename,
    };
  },
};
