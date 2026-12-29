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
// Remember domains whose search/listing pages require full JS rendering in the live tab
const spaListingDomains = new Set<string>();

function getHost(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./i, "").toLowerCase();
  } catch {
    return "";
  }
}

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

async function sendToContentScript<T>(tabId: number, msg: ExtensionMessage): Promise<T> {
  try {
    const res = (await chrome.tabs.sendMessage(tabId, msg)) as T;
    if (res !== undefined && res !== null) {
      return res;
    }
  } catch {
    // Content script not injected yet on this tab — inject and retry below
  }
  await ensureContentScript(tabId);
  return (await chrome.tabs.sendMessage(tabId, msg)) as T;
}

async function captureTabSnapshot(tabId: number): Promise<PageSnapshot> {
  const response = await sendToContentScript<{
    ok: boolean;
    snapshot?: PageSnapshot;
    error?: string;
  }>(tabId, {
    type: "CONTENT_CAPTURE_SNAPSHOT",
  });

  if (!response?.ok || !response.snapshot) {
    throw new Error(response?.error || "Failed to read webpage content.");
  }
  return response.snapshot;
}

/**
 * After loading a listing/category/search page in the live tab, wait briefly if the page
 * is still populating its product grid via AJAX/React (e.g. $.ajax -> #content_block).
 * Resolves immediately on fast SSR pages!
 */
function listingFingerprint(snap: PageSnapshot): string {
  const mainHrefs = snap.candidate_links
    .filter((l) => l.section === "main" && l.href)
    .map((l) => l.href as string);
  const head = mainHrefs.slice(0, 6).join("|");
  const tail = mainHrefs.slice(-6).join("|");
  return `${snap.url}::${mainHrefs.length}::${head}::${tail}`;
}

/**
 * Wait after clicking an in-place AJAX 'Next' / 'Load More' control until EITHER the URL
 * changes OR the product links on screen actually update (never re-snapshotting stale Page 1!).
 */
async function capturePaginatedSnapshotWithChangeWait(
  tabId: number,
  previousFingerprint: string,
  maxWaitMs = 6000
): Promise<PageSnapshot> {
  const deadline = Date.now() + maxWaitMs;
  await sleep(350);
  let snap = await captureTabSnapshot(tabId);
  while (Date.now() < deadline) {
    if (snap.detected_blocker !== "none") return snap;
    const fp = listingFingerprint(snap);
    const mainCount = snap.candidate_links.filter((l) => l.section === "main").length;
    if (fp !== previousFingerprint && mainCount > 0) {
      return snap;
    }
    await sleep(400);
    snap = await captureTabSnapshot(tabId);
  }
  return snap;
}

/**
 * Open a JS-rendered detail URL in a temporary background tab, snapshot it, and close it
 * immediately so the user's active listing tab (and any AJAX pagination handles) stay intact!
 */
async function captureUrlInBackgroundTab(url: string): Promise<PageSnapshot> {
  let bgTabId: number | undefined;
  try {
    const created = await chrome.tabs.create({ url, active: false });
    bgTabId = created.id;
    if (!bgTabId) {
      throw new Error("Could not open background tab.");
    }
    await waitForTabNavigationOrSettle(bgTabId, undefined, 15000);
    await sleep(350);
    return await captureTabSnapshot(bgTabId);
  } finally {
    if (bgTabId !== undefined) {
      chrome.tabs.remove(bgTabId).catch(() => {
        // ignore if already closed
      });
    }
  }
}

async function captureListingSnapshotWithAjaxWait(
  tabId: number,
  maxWaitMs = 3200
): Promise<PageSnapshot> {
  const deadline = Date.now() + maxWaitMs;
  let snap = await captureTabSnapshot(tabId);
  while (Date.now() < deadline) {
    const mainLinks = snap.candidate_links.filter((l) => l.section === "main").length;
    if (mainLinks >= 4 || snap.detected_blocker !== "none") {
      return snap;
    }
    await sleep(450);
    snap = await captureTabSnapshot(tabId);
  }
  return snap;
}

function waitForTabNavigationOrSettle(
  tabId: number,
  previousUrl: string | undefined,
  timeoutMs = 10000
): Promise<void> {
  return new Promise((resolve) => {
    let settled = false;
    let sawLoadingOrUrlChange = !previousUrl;
    let urlChangedTimer: ReturnType<typeof setTimeout> | null = null;
    const done = () => {
      if (settled) return;
      settled = true;
      chrome.tabs.onUpdated.removeListener(listener);
      clearTimeout(timer);
      if (urlChangedTimer) clearTimeout(urlChangedTimer);
      resolve();
    };
    const listener = (updatedTabId: number, info: chrome.tabs.TabChangeInfo) => {
      if (updatedTabId !== tabId) return;
      if (info.status === "loading") {
        sawLoadingOrUrlChange = true;
      }
      if (info.url && previousUrl && info.url !== previousUrl) {
        sawLoadingOrUrlChange = true;
        if (!urlChangedTimer) {
          urlChangedTimer = setTimeout(done, 1500);
        }
      }
      // Only settle on "complete" AFTER we actually observed navigation start (prevents
      // resolving prematurely on an idle homepage before search submission navigates!)
      if (info.status === "complete" && sawLoadingOrUrlChange) {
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

  // Keep MV3 service worker awake while an active research loop is running
  const keepAlive = setInterval(() => {
    chrome.runtime.getPlatformInfo(() => {
      // no-op heartbeat resets Chrome MV3's 30s idle timer
    });
  }, 20_000);

  let currentAction: NextAction = initialAction;

  try {
    while (!handle.cancelled) {
      if (
        currentAction.action_type === "finish" ||
        currentAction.action_type === "pause_for_user"
      ) {
        break;
      }

      // Parallel batch fetching (up to 12 pages per round-trip with 8x polite concurrency;
      // SSR listing pages ride in the same batch while JS SPAs auto-fallback to the live tab).
      if (
        currentAction.action_type === "batch_navigate" &&
        currentAction.batch_urls &&
        currentAction.batch_urls.length > 0
      ) {
        const listingSet = new Set(currentAction.listing_urls || []);
        const batchItems: StepBatchItem[] = [];
        const fallbackUrls: string[] = [];
        const fastFetchUrls: string[] = [];

        for (const u of currentAction.batch_urls) {
          if (listingSet.has(u) && spaListingDomains.has(getHost(u))) {
            fallbackUrls.push(u);
          } else {
            fastFetchUrls.push(u);
          }
        }

        if (fastFetchUrls.length > 0) {
          try {
            const batchRes = await sendToContentScript<{
              ok: boolean;
              results?: Array<{
                url: string;
                ok: boolean;
                snapshot?: PageSnapshot;
                needsTabFallback?: boolean;
                error?: string;
              }>;
            }>(tabId, {
              type: "CONTENT_FAST_FETCH_BATCH",
              urls: fastFetchUrls,
              listingUrls: Array.from(listingSet),
            });

            if (batchRes?.ok && batchRes.results) {
              for (const item of batchRes.results) {
                if (item.ok && item.snapshot) {
                  batchItems.push({ page: item.snapshot, requested_url: item.url });
                } else if (item.needsTabFallback) {
                  if (listingSet.has(item.url)) {
                    spaListingDomains.add(getHost(item.url));
                  }
                  fallbackUrls.push(item.url);
                } else {
                  batchItems.push({
                    page_error: item.error || "Fast batch fetch failed.",
                    failed_url: item.url,
                    requested_url: item.url,
                  });
                }
              }
            } else {
              fallbackUrls.push(...fastFetchUrls);
            }
          } catch {
            fallbackUrls.push(...fastFetchUrls);
          }
        }

        // Fall back to tab rendering only for JS-rendered SPA/AJAX URLs in this batch.
        // Detail URLs render in a temporary background tab so the active listing tab & AJAX
        // pagination handles are NEVER clobbered!
        for (const url of fallbackUrls) {
          if (handle.cancelled) break;
          try {
            if (listingSet.has(url)) {
              const loadPromise = waitForTabNavigationOrSettle(tabId, undefined, 15000);
              await chrome.tabs.update(tabId, { url });
              await loadPromise;
              await sleep(500);
              const snap = await captureListingSnapshotWithAjaxWait(tabId);
              batchItems.push({ page: snap, requested_url: url });
            } else {
              const snap = await captureUrlInBackgroundTab(url);
              batchItems.push({ page: snap, requested_url: url });
            }
          } catch (tabErr) {
            batchItems.push({
              page_error:
                tabErr instanceof Error ? tabErr.message : "Tab fallback error.",
              failed_url: url,
              requested_url: url,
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
      let requestedUrl: string | undefined;
      let pageError: string | undefined;
      let fastSnapshot: PageSnapshot | undefined;
      let expectAjaxListingAfterNav = false;
      let paginateBeforeFingerprint: string | null = null;

      try {
        if (currentAction.action_type === "navigate" && currentAction.target_url) {
          failedUrl = currentAction.target_url;
          requestedUrl = currentAction.target_url;
          const isListingTarget = (currentAction.listing_urls || []).includes(
            currentAction.target_url
          );
          expectAjaxListingAfterNav = isListingTarget || Boolean(currentAction.prefer_live_tab);
          const mustUseLiveTab =
            Boolean(currentAction.prefer_live_tab) ||
            (isListingTarget && spaListingDomains.has(getHost(currentAction.target_url)));

          // Try ultra-fast same-origin HTML fetch first (~30-150ms); automatically falls back
          // to background-tab (for detail pages) or active-tab (for listing pages) on SPAs.
          let usedFastFetch = false;
          if (!mustUseLiveTab) {
            try {
              const fastRes = await sendToContentScript<{
                ok: boolean;
                snapshot?: PageSnapshot;
                needsTabFallback?: boolean;
              }>(tabId, {
                type: "CONTENT_FAST_FETCH",
                url: currentAction.target_url,
                expectListing: isListingTarget,
              });
              if (fastRes?.ok && fastRes.snapshot) {
                fastSnapshot = fastRes.snapshot;
                usedFastFetch = true;
              } else if (fastRes?.needsTabFallback && isListingTarget) {
                spaListingDomains.add(getHost(currentAction.target_url));
              }
            } catch {
              usedFastFetch = false;
            }
          }

          if (!usedFastFetch) {
            if (!isListingTarget && !currentAction.prefer_live_tab) {
              // Render SPA detail page in a temporary background tab to preserve active listing tab
              fastSnapshot = await captureUrlInBackgroundTab(currentAction.target_url);
            } else {
              const loadPromise = waitForTabNavigationOrSettle(tabId, undefined, 15000);
              await chrome.tabs.update(tabId, { url: currentAction.target_url });
              await loadPromise;
              await sleep(550);
            }
          }
        } else if (
          currentAction.action_type === "search" ||
          currentAction.action_type === "click" ||
          currentAction.action_type === "paginate" ||
          currentAction.action_type === "scroll"
        ) {
          expectAjaxListingAfterNav =
            currentAction.action_type === "search" ||
            currentAction.action_type === "paginate";
          const beforeTab = await chrome.tabs.get(tabId).catch(() => null);
          if (
            currentAction.action_type === "paginate" ||
            currentAction.action_type === "scroll"
          ) {
            const beforeSnap = await captureTabSnapshot(tabId).catch(() => null);
            if (beforeSnap) {
              paginateBeforeFingerprint = listingFingerprint(beforeSnap);
            }
          }
          const loadPromise =
            currentAction.action_type === "scroll"
              ? sleep(350)
              : currentAction.action_type === "paginate"
              ? sleep(250)
              : waitForTabNavigationOrSettle(tabId, beforeTab?.url, 10000);

          const execRes = await sendToContentScript<{
            ok: boolean;
            targetUrl?: string;
            error?: string;
          }>(tabId, {
            type: "CONTENT_EXECUTE_ACTION",
            action: currentAction,
          });

          if (!execRes?.ok) {
            throw new Error(execRes?.error || "Browser action failed.");
          }

          if (execRes.targetUrl) {
            failedUrl = execRes.targetUrl;
            requestedUrl = execRes.targetUrl;
            paginateBeforeFingerprint = null;
            const navPromise = waitForTabNavigationOrSettle(tabId, beforeTab?.url, 15000);
            await chrome.tabs.update(tabId, { url: execRes.targetUrl });
            await navPromise;
            await sleep(500);
          } else {
            await loadPromise;
            if (currentAction.action_type === "search") {
              await sleep(700);
            } else if (currentAction.action_type === "click") {
              await sleep(250);
            }
          }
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
          requested_url: requestedUrl,
        });
      } else if (fastSnapshot) {
        stepRes = await api.submitStep(taskId, {
          page: fastSnapshot,
          requested_url: requestedUrl,
        });
      } else {
        try {
          const snapshot = paginateBeforeFingerprint
            ? await capturePaginatedSnapshotWithChangeWait(
                tabId,
                paginateBeforeFingerprint,
                currentAction.action_type === "scroll" ? 2800 : 6000
              )
            : expectAjaxListingAfterNav
            ? await captureListingSnapshotWithAjaxWait(tabId)
            : await captureTabSnapshot(tabId);
          stepRes = await api.submitStep(taskId, {
            page: snapshot,
            requested_url: requestedUrl,
          });
        } catch (capErr) {
          const tab = await chrome.tabs.get(tabId);
          stepRes = await api.submitStep(taskId, {
            page_error: capErr instanceof Error ? capErr.message : "Page capture error.",
            failed_url: tab.url,
            requested_url: requestedUrl,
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
    clearInterval(keepAlive);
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
    } catch (err) {
      sendResponse({
        ok: false,
        error: err instanceof Error ? err.message : "Extension background error.",
      });
    }
  })();

  return true;
});

