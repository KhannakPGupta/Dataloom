/**
 * General-purpose Content Script for Dataloom.
 *
 * Captures a compact, sanitized DOM snapshot (zero scripts, zero passwords,
 * zero hardcoded site selectors) and executes safe read/search/navigation actions
 * on the user's active tab.
 */

import type {
  BlockerType,
  ExtensionMessage,
  InteractiveElement,
  NextAction,
  PageKind,
  PageSnapshot,
} from "../shared/types";

const HANDLE_ATTR = "data-dataloom-id";
const MUTATING_KEYWORDS =
  /\b(buy now|checkout|place order|purchase|pay now|add to cart|delete account|remove all|confirm payment)\b/i;

function isVisible(el: Element): boolean {
  const htmlEl = el as HTMLElement;
  if (!htmlEl || htmlEl.hidden) return false;
  const style = window.getComputedStyle(htmlEl);
  if (
    style.display === "none" ||
    style.visibility === "hidden" ||
    parseFloat(style.opacity || "1") === 0
  ) {
    return false;
  }
  const rect = htmlEl.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
}

function classifySection(el: Element): InteractiveElement["section"] {
  let curr: Element | null = el;
  while (curr && curr !== document.body) {
    const tag = curr.tagName.toLowerCase();
    const role = (curr.getAttribute("role") || "").toLowerCase();
    const cls = `${curr.id || ""} ${curr.className || ""}`.toLowerCase();

    if (
      tag === "aside" ||
      role === "complementary" ||
      /\b(sidebar|related|recommend|also-like|promo|ad-slot)\b/.test(cls)
    ) {
      return "sidebar";
    }
    if (tag === "footer" || role === "contentinfo") return "footer";
    if (tag === "nav" || role === "navigation") return "nav";
    if (tag === "header" || role === "banner") return "header";
    if (tag === "main" || tag === "article" || role === "main") return "main";
    curr = curr.parentElement;
  }
  return "main";
}

function detectBlocker(): BlockerType {
  const bodyText = (document.body?.innerText || "").slice(0, 4000).toLowerCase();

  // Detect CAPTCHA / anti-bot gates (never attempt bypass)
  const hasCaptchaFrame = Boolean(
    document.querySelector(
      'iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[src*="challenges.cloudflare"], .g-recaptcha, .h-captcha, .cf-turnstile'
    )
  );
  if (
    hasCaptchaFrame ||
    /\b(verify you are human|complete the captcha|are you a robot|just a moment\.\.\.)\b/i.test(
      bodyText
    )
  ) {
    return "captcha";
  }

  if (/\b(429 too many requests|rate limit exceeded|slow down)\b/i.test(bodyText)) {
    return "rate_limit";
  }

  // Detect blocking login walls (password input present while main readable text is very short)
  const visiblePassword = Array.from(
    document.querySelectorAll('input[type="password"]')
  ).some(isVisible);
  if (visiblePassword && bodyText.length < 900) {
    return "login_wall";
  }

  if (
    /\b(subscribe to continue reading|unlock this article|members-only content|paywall)\b/i.test(
      bodyText
    )
  ) {
    return "paywall";
  }

  return "none";
}

function extractStructuredBlocks(): Record<string, string>[] {
  const blocks: Record<string, string>[] = [];
  const seen = new Set<string>();

  // 1. Definition lists (<dl><dt>Label</dt><dd>Value</dd></dl>)
  document.querySelectorAll("dl").forEach((dl) => {
    if (!isVisible(dl) || classifySection(dl) === "sidebar") return;
    const dts = dl.querySelectorAll("dt");
    dts.forEach((dt) => {
      const dd = dt.nextElementSibling;
      if (dd && dd.tagName.toLowerCase() === "dd") {
        const k = dt.textContent?.replace(/\s+/g, " ").trim() || "";
        const v = dd.textContent?.replace(/\s+/g, " ").trim() || "";
        if (k && v && k.length <= 60 && !seen.has(k.toLowerCase())) {
          seen.add(k.toLowerCase());
          blocks.push({ [k]: v.slice(0, 300) });
        }
      }
    });
  });

  // 2. Two-column specification tables
  document.querySelectorAll("table tr").forEach((tr) => {
    if (blocks.length >= 60 || !isVisible(tr) || classifySection(tr) === "sidebar") return;
    const cells = tr.querySelectorAll("th, td");
    if (cells.length === 2) {
      const k = cells[0].textContent?.replace(/\s+/g, " ").trim() || "";
      const v = cells[1].textContent?.replace(/\s+/g, " ").trim() || "";
      if (k && v && k.length <= 60 && !seen.has(k.toLowerCase())) {
        seen.add(k.toLowerCase());
        blocks.push({ [k]: v.slice(0, 300) });
      }
    }
  });

  return blocks;
}

function extractMainText(): string {
  const root =
    document.querySelector("main, article, [role='main']") || document.body;
  if (!root) return "";

  // Clone and strip non-content / sensitive nodes so we minimize payload cleanly
  const clone = root.cloneNode(true) as HTMLElement;
  clone
    .querySelectorAll(
      "script, style, noscript, svg, iframe, aside, nav, footer, input[type='password'], [aria-hidden='true']"
    )
    .forEach((node) => node.remove());

  const rawText = (clone.innerText || clone.textContent || "")
    .split("\n")
    .map((line) => line.replace(/[ \t]+/g, " ").trim())
    .filter((line) => line.length > 0)
    .join("\n");

  return rawText.slice(0, 12000);
}

function assignHandle(el: Element, counter: { n: number }): string {
  const existing = el.getAttribute(HANDLE_ATTR);
  if (existing) return existing;
  counter.n += 1;
  const handle = `dl-${counter.n}`;
  el.setAttribute(HANDLE_ATTR, handle);
  return handle;
}

function capturePageSnapshot(): PageSnapshot {
  const counter = { n: 0 };
  const url = window.location.href;
  const domain = window.location.hostname.replace(/^www\./i, "").toLowerCase();
  const title = document.title || "";
  const metaDesc =
    document
      .querySelector('meta[name="description"]')
      ?.getAttribute("content")
      ?.trim() || "";

  const searchInputs: InteractiveElement[] = [];
  const navigationLinks: InteractiveElement[] = [];
  const candidateLinks: InteractiveElement[] = [];
  const paginationControls: InteractiveElement[] = [];

  // 1. Visible search inputs (strictly skip password/hidden inputs)
  document
    .querySelectorAll(
      'input[type="search"], input[type="text"], input:not([type]), textarea'
    )
    .forEach((el) => {
      if (searchInputs.length >= 6 || !isVisible(el)) return;
      const input = el as HTMLInputElement;
      const hint = `${input.type} ${input.name} ${input.id} ${input.placeholder} ${
        input.getAttribute("aria-label") || ""
      }`.toLowerCase();
      if (
        input.type === "search" ||
        /\b(search|find|query|keyword|lookup|filter)\b/.test(hint)
      ) {
        searchInputs.push({
          handle: assignHandle(el, counter),
          tag: "input",
          role: input.getAttribute("role") || "searchbox",
          text: "",
          input_type: input.type || "text",
          placeholder: input.placeholder || null,
          aria_label: input.getAttribute("aria-label") || null,
          section: classifySection(el),
          snippet: "",
        });
      }
    });

  // 2. Visible links categorized into nav, pagination, and main content candidates
  const seenHrefs = new Set<string>();
  document.querySelectorAll("a[href]").forEach((el) => {
    if (!isVisible(el)) return;
    const anchor = el as HTMLAnchorElement;
    const href = anchor.href;
    if (!href || !/^https?:\/\//i.test(href)) return;

    const text = (anchor.innerText || anchor.textContent || "")
      .replace(/\s+/g, " ")
      .trim();
    const aria = anchor.getAttribute("aria-label") || "";
    const combinedLabel = `${text} ${aria}`.trim();
    if (!combinedLabel && !anchor.querySelector("img[alt]")) return;

    const section = classifySection(anchor);

    // Pagination check
    const isPagination =
      anchor.rel === "next" ||
      /^(next|next page|more results|load more|›|»|page \d+)$/i.test(combinedLabel) ||
      Boolean(anchor.closest('[aria-label*="pagination" i], .pagination, .pager'));

    if (isPagination && paginationControls.length < 8) {
      paginationControls.push({
        handle: assignHandle(anchor, counter),
        tag: "a",
        role: "pagination",
        text: combinedLabel.slice(0, 60),
        href,
        aria_label: aria || null,
        section,
        snippet: "",
      });
      return;
    }

    if (seenHrefs.has(href)) return;
    seenHrefs.add(href);

    if ((section === "nav" || section === "header") && navigationLinks.length < 25) {
      navigationLinks.push({
        handle: assignHandle(anchor, counter),
        tag: "a",
        role: "navigation",
        text: combinedLabel.slice(0, 100),
        href,
        section,
        snippet: "",
      });
      return;
    }

    if (candidateLinks.length < 60 && combinedLabel.length >= 3) {
      // Grab surrounding card text (capped) so listing prices & summaries can be merged later
      const card = anchor.closest("article, li, .card, .product, .item, tr, div");
      const cardSnippet = (card?.textContent || "")
        .replace(/\s+/g, " ")
        .trim()
        .slice(0, 220);

      candidateLinks.push({
        handle: assignHandle(anchor, counter),
        tag: "a",
        role: "link",
        text: combinedLabel.slice(0, 140),
        href,
        section,
        snippet: cardSnippet,
      });
    }
  });

  const mainText = extractMainText();
  const structuredBlocks = extractStructuredBlocks();
  const pathLower = window.location.pathname.toLowerCase();
  const hasQueryParam = /[?&](q|query|search|s|keyword)=/i.test(window.location.search);

  let pageHint: PageKind = "unknown";
  if (hasQueryParam) {
    pageHint = "search";
  } else if (pathLower === "/" || pathLower === "" || pathLower === "/home") {
    pageHint = candidateLinks.length >= 6 ? "listing" : "home";
  } else if (paginationControls.length > 0 || candidateLinks.length >= 8) {
    pageHint = "listing";
  } else if (mainText.length >= 250 || structuredBlocks.length >= 2) {
    pageHint = "detail";
  }

  const hasInfiniteScroll = Boolean(
    document.querySelector('[data-infinite-scroll], .infinite-scroll, [aria-busy="true"]')
  );

  return {
    url,
    domain,
    title,
    meta_description: metaDesc,
    page_hint: pageHint,
    search_inputs: searchInputs,
    navigation_links: navigationLinks,
    candidate_links: candidateLinks,
    pagination_controls: paginationControls,
    main_text: mainText,
    structured_blocks: structuredBlocks,
    has_infinite_scroll: hasInfiniteScroll,
    detected_blocker: detectBlocker(),
  };
}

function executeActionInPage(action: NextAction): {
  ok: boolean;
  navigated?: boolean;
  targetUrl?: string;
  error?: string;
} {
  if (action.action_type === "scroll") {
    window.scrollBy({ top: Math.round(window.innerHeight * 0.85), behavior: "smooth" });
    return { ok: true };
  }

  if (action.action_type === "search") {
    const query = (action.query || "").trim();
    if (!query) return { ok: false, error: "Empty search query." };

    let input: HTMLInputElement | null = action.target_handle
      ? (document.querySelector(`[${HANDLE_ATTR}="${action.target_handle}"]`) as HTMLInputElement)
      : null;

    if (!input) {
      input = document.querySelector(
        'input[type="search"], input[name*="search" i], input[placeholder*="search" i]'
      );
    }
    if (!input) {
      return { ok: false, error: "Could not locate search input on the page." };
    }

    input.focus();
    // Use native value setter so React/Vue controlled inputs update cleanly
    const nativeSetter = Object.getOwnPropertyDescriptor(
      window.HTMLInputElement.prototype,
      "value"
    )?.set;
    if (nativeSetter) {
      nativeSetter.call(input, query);
    } else {
      input.value = query;
    }
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));

    const form = input.closest("form");
    if (form) {
      if (typeof form.requestSubmit === "function") {
        form.requestSubmit();
      } else {
        form.submit();
      }
      return { ok: true, navigated: true };
    }

    // Fallback: dispatch Enter key press
    input.dispatchEvent(
      new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, bubbles: true })
    );
    input.dispatchEvent(
      new KeyboardEvent("keyup", { key: "Enter", code: "Enter", keyCode: 13, bubbles: true })
    );
    return { ok: true, navigated: true };
  }

  if (action.action_type === "click" || action.action_type === "paginate") {
    const el = action.target_handle
      ? (document.querySelector(`[${HANDLE_ATTR}="${action.target_handle}"]`) as HTMLElement)
      : null;
    if (!el) {
      return { ok: false, error: "Target element not found on current page." };
    }
    const label = `${el.innerText || ""} ${el.getAttribute("aria-label") || ""}`;
    if (MUTATING_KEYWORDS.test(label) && !action.requires_confirmation) {
      return {
        ok: false,
        error: `Blocked potentially mutating action ('${label.trim()}') without confirmation.`,
      };
    }
    if (el instanceof HTMLAnchorElement && el.href) {
      return { ok: true, targetUrl: el.href };
    }
    el.click();
    return { ok: true, navigated: true };
  }

  return { ok: true };
}

// Guard against duplicate listener registration on re-injection
const GLOBAL_FLAG = "__DATALOOM_CONTENT_READY__";
if (!(window as unknown as Record<string, boolean>)[GLOBAL_FLAG]) {
  (window as unknown as Record<string, boolean>)[GLOBAL_FLAG] = true;

  chrome.runtime.onMessage.addListener((message: ExtensionMessage, _sender, sendResponse) => {
    if (message.type === "CONTENT_CAPTURE_SNAPSHOT") {
      try {
        sendResponse({ ok: true, snapshot: capturePageSnapshot() });
      } catch (err) {
        sendResponse({
          ok: false,
          error: err instanceof Error ? err.message : "Failed to capture page snapshot.",
        });
      }
      return true;
    }

    if (message.type === "CONTENT_EXECUTE_ACTION") {
      try {
        sendResponse(executeActionInPage(message.action));
      } catch (err) {
        sendResponse({
          ok: false,
          error: err instanceof Error ? err.message : "Failed to execute browser action.",
        });
      }
      return true;
    }

    return false;
  });
}
