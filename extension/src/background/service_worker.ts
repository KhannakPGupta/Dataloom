/**
 * Chrome Manifest V3 Background Service Worker for Dataloom.
 *
 * Coordinates multi-page navigation on the user's active tab, talks to the
 * FastAPI backend research loop, and triggers local file downloads (.xlsx/.csv/.json)
 * via chrome.downloads.download.
 */

import { api } from "../shared/api";
import type {
  ActiveTabInfo,
  ExtensionMessage,
  NextAction,
  PageSnapshot,
  StepBatchItem,
  TaskSessionState,
} from "../shared/types";

interface LoopHandle {
  cancelled: boolean;
  tabId: number;
}

const activeLoops = new Map<string, LoopHandle>();

// Open the Side Panel automatically when the user clicks the Dataloom toolbar icon
if (chrome.sidePanel?.setPanelBehavior) {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {
    // ignore on unsupported Chrome versions
  });
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function getActiveTab(): Promise<ActiveTabInfo> {
  let tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  let tab = tabs.find((t) => t.id && t.url && /^https?:\/\//i.test(t.url));

  if (!tab) {
    // Fallback: pick any active http(s) tab across normal browser windows
    tabs = await chrome.tabs.query({ active: true, windowType: "normal" });
    tab = tabs.find((t) => t.id && t.url && /^https?:\/\//i.test(t.url));
  }

  if (!tab?.id || !tab.url) {
    throw new Error(
      "No active webpage tab found. Click a website tab (http:// or https://) first."
    );
  }

  const parsed = new URL(tab.url);
  return {
    tabId: tab.id,
    url: tab.url,
    domain: parsed.hostname.replace(/^www\./i, "").toLowerCase(),
    title: tab.title || parsed.hostname,
  };
}

async function ensureContentScript(tabId: number): Promise<void> {
  await chrome.scripting.executeScript({
    target: { tabId },
    files: ["content.js"],
  });
}

async function captureTabSnapshot(tabId: number): Promise<PageSnapshot> {
  await ensureContentScript(tabId);
  const response = (await chrome.tabs.sendMessage(tabId, {
    type: "CONTENT_CAPTURE_SNAPSHOT",
  } satisfies ExtensionMessage)) as { ok: boolean; snapshot?: PageSnapshot; error?: string };

  if (!response?.ok || !response.snapshot) {
    throw new Error(response?.error || "Failed to read webpage content.");
  }
  return response.snapshot;
}

function waitForTabComplete(tabId: number, timeoutMs = 15000): Promise<void> {
  return new Promise((resolve) => {
    let settled = false;
    const done = () => {
      if (settled) return;
      settled = true;
      chrome.tabs.onUpdated.removeListener(listener);
      clearTimeout(timer);
      resolve();
    };
    const listener = (updatedTabId: number, info: chrome.tabs.TabChangeInfo) => {
      if (updatedTabId === tabId && info.status === "complete") {
        done();
      }
    };
    chrome.tabs.onUpdated.addListener(listener);
    const timer = setTimeout(done, timeoutMs);
  });
}

function broadcastMessage(msg: ExtensionMessage): void {
  chrome.runtime.sendMessage(msg).catch(() => {
    // Side Panel may be closed momentarily; state stays live on backend
  });
}

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

async function runResearchLoop(
  taskId: string,
  tabId: number,
  initialAction: NextAction
): Promise<void> {
  // Cancel any stale loop for the same task
  const existing = activeLoops.get(taskId);
  if (existing) existing.cancelled = true;

  const handle: LoopHandle = { cancelled: false, tabId };
  activeLoops.set(taskId, handle);

  let currentAction: NextAction = initialAction;

  try {
    while (!handle.cancelled) {
      if (
        currentAction.action_type === "finish" ||
        currentAction.action_type === "pause_for_user"
      ) {
        break;
      }

      // Parallel 6x batch fetching (used automatically once SiteExtractionBlueprint is learned)
      if (
        currentAction.action_type === "batch_navigate" &&
        currentAction.batch_urls &&
        currentAction.batch_urls.length > 0
      ) {
        const urls = currentAction.batch_urls;
        const batchItems: StepBatchItem[] = [];
        const fallbackUrls: string[] = [];

        try {
          await ensureContentScript(tabId);
          const batchRes = (await chrome.tabs.sendMessage(tabId, {
            type: "CONTENT_FAST_FETCH_BATCH",
            urls,
          } satisfies ExtensionMessage)) as {
            ok: boolean;
            results?: Array<{
              url: string;
              ok: boolean;
              snapshot?: PageSnapshot;
              needsTabFallback?: boolean;
              error?: string;
            }>;
          };

          if (batchRes?.ok && batchRes.results) {
            for (const item of batchRes.results) {
              if (item.ok && item.snapshot) {
                batchItems.push({ page: item.snapshot });
              } else if (item.needsTabFallback) {
                fallbackUrls.push(item.url);
              } else {
                batchItems.push({
                  page_error: item.error || "Fast batch fetch failed.",
                  failed_url: item.url,
                });
              }
            }
          } else {
            fallbackUrls.push(...urls);
          }
        } catch {
          fallbackUrls.push(...urls);
        }

        // Fall back to active-tab loading only for JS-rendered SPA URLs in this batch
        for (const url of fallbackUrls) {
          if (handle.cancelled) break;
          try {
            const loadPromise = waitForTabComplete(tabId);
            await chrome.tabs.update(tabId, { url });
            await loadPromise;
            await sleep(200);
            const snap = await captureTabSnapshot(tabId);
            batchItems.push({ page: snap });
          } catch (tabErr) {
            batchItems.push({
              page_error:
                tabErr instanceof Error ? tabErr.message : "Tab fallback error.",
              failed_url: url,
            });
          }
        }

        if (handle.cancelled) break;

        const batchStepRes = await api.submitStepBatch(taskId, batchItems);
        const updatedTask: TaskSessionState = batchStepRes.task;
        currentAction = batchStepRes.next_action;

        broadcastMessage({
          type: "TASK_STATE_UPDATED",
          task: updatedTask,
          lastAction: currentAction,
        });

        if (
          updatedTask.status === "paused" ||
          updatedTask.status === "stopped" ||
          updatedTask.status === "completed" ||
          updatedTask.status === "failed"
        ) {
          break;
        }
        continue;
      }

      let failedUrl: string | undefined;
      let pageError: string | undefined;
      let fastSnapshot: PageSnapshot | undefined;

      try {
        if (currentAction.action_type === "navigate" && currentAction.target_url) {
          failedUrl = currentAction.target_url;

          // Ultra-fast same-origin HTML fetch first (~30-80ms); falls back automatically
          // to full browser-tab navigation if the page is a client-rendered JS SPA.
          let usedFastFetch = false;
          try {
            await ensureContentScript(tabId);
            const fastRes = (await chrome.tabs.sendMessage(tabId, {
              type: "CONTENT_FAST_FETCH",
              url: currentAction.target_url,
            } satisfies ExtensionMessage)) as {
              ok: boolean;
              snapshot?: PageSnapshot;
              needsTabFallback?: boolean;
            };
            if (fastRes?.ok && fastRes.snapshot) {
              fastSnapshot = fastRes.snapshot;
              usedFastFetch = true;
            }
          } catch {
            usedFastFetch = false;
          }

          if (!usedFastFetch) {
            const loadPromise = waitForTabComplete(tabId);
            await chrome.tabs.update(tabId, { url: currentAction.target_url });
            await loadPromise;
            await sleep(200);
          }
        } else if (
          currentAction.action_type === "search" ||
          currentAction.action_type === "click" ||
          currentAction.action_type === "paginate" ||
          currentAction.action_type === "scroll"
        ) {
          await ensureContentScript(tabId);
          const loadPromise =
            currentAction.action_type === "scroll" ||
            currentAction.action_type === "paginate"
              ? sleep(500)
              : waitForTabComplete(tabId, 3000);

          const execRes = (await chrome.tabs.sendMessage(tabId, {
            type: "CONTENT_EXECUTE_ACTION",
            action: currentAction,
          } satisfies ExtensionMessage)) as {
            ok: boolean;
            targetUrl?: string;
            error?: string;
          };

          if (!execRes?.ok) {
            throw new Error(execRes?.error || "Browser action failed.");
          }

          if (execRes.targetUrl) {
            failedUrl = execRes.targetUrl;
            const navPromise = waitForTabComplete(tabId);
            await chrome.tabs.update(tabId, { url: execRes.targetUrl });
            await navPromise;
          } else {
            await loadPromise;
          }
          await sleep(200);
        }
      } catch (navErr) {
        pageError = navErr instanceof Error ? navErr.message : "Navigation error.";
      }

      if (handle.cancelled) break;

      let stepRes;
      if (pageError) {
        stepRes = await api.submitStep(taskId, {
          page_error: pageError,
          failed_url: failedUrl,
        });
      } else if (fastSnapshot) {
        stepRes = await api.submitStep(taskId, { page: fastSnapshot });
      } else {
        try {
          const snapshot = await captureTabSnapshot(tabId);
          stepRes = await api.submitStep(taskId, { page: snapshot });
        } catch (capErr) {
          const tab = await chrome.tabs.get(tabId);
          stepRes = await api.submitStep(taskId, {
            page_error: capErr instanceof Error ? capErr.message : "Page capture error.",
            failed_url: tab.url,
          });
        }
      }

      const updatedTask: TaskSessionState = stepRes.task;
      currentAction = stepRes.next_action;

      broadcastMessage({
        type: "TASK_STATE_UPDATED",
        task: updatedTask,
        lastAction: currentAction,
      });

      if (
        updatedTask.status === "paused" ||
        updatedTask.status === "stopped" ||
        updatedTask.status === "completed" ||
        updatedTask.status === "failed"
      ) {
        break;
      }

      const delay = updatedTask.limits.polite_delay_ms ?? 0;
      if (delay > 0) {
        await sleep(Math.min(delay, 5000));
      }
    }
  } catch (err) {
    broadcastMessage({
      type: "LOOP_ERROR",
      message: err instanceof Error ? err.message : "Research loop stopped unexpectedly.",
    });
  } finally {
    if (activeLoops.get(taskId) === handle) {
      activeLoops.delete(taskId);
    }
  }
}

chrome.runtime.onMessage.addListener((message: ExtensionMessage, _sender, sendResponse) => {
  (async () => {
    try {
      if (message.type === "GET_ACTIVE_TAB_INFO") {
        const info = await getActiveTab();
        sendResponse({ ok: true, tab: info });
        return;
      }

      if (message.type === "CAPTURE_ACTIVE_PAGE") {
        const tab = await getActiveTab();
        const snapshot = await captureTabSnapshot(tab.tabId);
        sendResponse({ ok: true, snapshot, tab });
        return;
      }

      if (
        message.type === "START_RESEARCH_LOOP" ||
        message.type === "RESUME_RESEARCH_LOOP"
      ) {
        const tab = await getActiveTab();
        const action =
          message.type === "START_RESEARCH_LOOP"
            ? message.firstAction
            : message.nextAction;
        // Fire-and-forget loop; updates stream via TASK_STATE_UPDATED messages
        void runResearchLoop(message.taskId, tab.tabId, action);
        sendResponse({ ok: true });
        return;
      }

      if (
        message.type === "PAUSE_RESEARCH_LOOP" ||
        message.type === "STOP_RESEARCH_LOOP"
      ) {
        const handle = activeLoops.get(message.taskId);
        if (handle) {
          handle.cancelled = true;
          activeLoops.delete(message.taskId);
        }
        sendResponse({ ok: true });
        return;
      }

      if (message.type === "DOWNLOAD_EXPORT") {
        const result = await api.fetchExportBytes(
          message.taskId,
          message.format,
          message.filename,
          Boolean(message.autoForget)
        );
        const base64 = arrayBufferToBase64(result.bytes);
        const dataUrl = `data:${result.contentType};base64,${base64}`;
        const downloadId = await chrome.downloads.download({
          url: dataUrl,
          filename: result.filename,
          saveAs: false,
          conflictAction: "uniquify",
        });
        sendResponse({
          ok: true,
          downloadId,
          filename: result.filename,
        });
        return;
      }
    } catch (err) {
      sendResponse({
        ok: false,
        error: err instanceof Error ? err.message : "Extension background error.",
      });
    }
  })();

  return true;
});

