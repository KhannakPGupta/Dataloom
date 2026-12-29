/**
 * General-purpose Content Script for Dataloom.
 *
 * Captures complete, sanitized DOM snapshots (including JSON-LD structured data,
 * full specification tables, definition lists, and readable main content) and
 * supports ultra-fast same-origin HTML fetching with automatic SPA fallback.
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

function isVisibleInLiveDoc(el: Element, isLiveDoc: boolean): boolean {
  if (!isLiveDoc) return true;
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

function classifySection(el: Element, doc: Document): InteractiveElement["section"] {
  let curr: Element | null = el;
  while (curr && curr !== doc.body) {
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

function detectBlocker(doc: Document, isLiveDoc: boolean): BlockerType {
  const titleLower = (doc.title || "").toLowerCase();
  const fullBody = (isLiveDoc ? doc.body?.innerText : doc.body?.textContent) || "";
  const bodyText = fullBody.slice(0, 4000).toLowerCase();
  const hasSubstantialContent = fullBody.trim().length >= 1200;

  const isChallengeTitle =
    /\b(just a moment|attention required|verify you are human|access denied|robot check|security check)\b/i.test(
      titleLower
    );

  // Many normal e-commerce pages (e.g. Magento/Shopify) include hidden or footer
  // reCAPTCHA widgets for "Write a Review" / newsletter forms. Only treat a CAPTCHA
  // widget as a page blocker when the page is actually a challenge interstitial
  // (challenge title or thin/gated body), NOT a full public product/listing page.
  const captchaEls = Array.from(
    doc.querySelectorAll(
      'iframe[src*="challenges.cloudflare"], .cf-turnstile, iframe[src*="hcaptcha"], .h-captcha, iframe[src*="recaptcha"], .g-recaptcha'
    )
  );
  const hasVisibleCaptcha = captchaEls.some((el) => {
    if (el.closest("footer, form[action*='review' i], form[action*='newsletter' i], form[action*='contact' i]")) {
      return false;
    }
    return isVisibleInLiveDoc(el, isLiveDoc);
  });

  const hasChallengePhrase =
    /\b(verify you are human|complete the captcha|are you a robot|just a moment\.\.\.|checking your browser before accessing)\b/i.test(
      bodyText
    );

  if (
    isChallengeTitle ||
    (hasChallengePhrase && !hasSubstantialContent) ||
    (hasVisibleCaptcha && !hasSubstantialContent)
  ) {
    return "captcha";
  }

  if (/\b(429 too many requests|rate limit exceeded|slow down)\b/i.test(bodyText) && !hasSubstantialContent) {
    return "rate_limit";
  }

  const visiblePassword = Array.from(
    doc.querySelectorAll('input[type="password"]')
  ).some((el) => isVisibleInLiveDoc(el, isLiveDoc));
  if (visiblePassword && bodyText.length < 900) {
    return "login_wall";
  }

  if (
    /\b(subscribe to continue reading|unlock this article|members-only content|paywall)\b/i.test(
      bodyText
    ) &&
    !hasSubstantialContent
  ) {
    return "paywall";
  }

  return "none";
}

function extractJsonLdBlocks(doc: Document): Record<string, string>[] {
  const blocks: Record<string, string>[] = [];
  const seen = new Set<string>();

  const pushKv = (key: string, val: unknown) => {
    if (val === null || val === undefined) return;
    let strVal = "";
    if (Array.isArray(val)) {
      strVal = val
        .map((item) => {
          if (typeof item === "string" || typeof item === "number") return String(item);
          if (item && typeof item === "object" && "text" in item) {
            return String((item as Record<string, unknown>).text || "");
          }
          if (item && typeof item === "object" && "name" in item) {
            return String((item as Record<string, unknown>).name || "");
          }
          return "";
        })
        .filter(Boolean)
        .join("\n");
    } else if (typeof val === "object") {
      const obj = val as Record<string, unknown>;
      if ("price" in obj) {
        const cur = obj.priceCurrency ? `${obj.priceCurrency} ` : "";
        strVal = `${cur}${obj.price}`;
      } else if ("name" in obj) {
        strVal = String(obj.name);
      } else if ("value" in obj) {
        const unit = obj.unitText ? ` ${obj.unitText}` : "";
        strVal = `${obj.value}${unit}`;
      }
    } else {
      strVal = String(val);
    }

    const cleanKey = key.replace(/([a-z])([A-Z])/g, "$1 $2").trim();
    const cleanVal = strVal.trim();
    if (cleanKey && cleanVal && !seen.has(cleanKey.toLowerCase())) {
      seen.add(cleanKey.toLowerCase());
      blocks.push({ [cleanKey]: cleanVal.slice(0, 1500) });
    }
  };

  doc.querySelectorAll('script[type="application/ld+json"]').forEach((script) => {
    try {
      const parsed = JSON.parse(script.textContent || "");
      const items = Array.isArray(parsed)
        ? parsed
        : parsed?.["@graph"] && Array.isArray(parsed["@graph"])
          ? parsed["@graph"]
          : [parsed];

      for (const item of items) {
        if (!item || typeof item !== "object") continue;
        const rec = item as Record<string, unknown>;
        for (const [k, v] of Object.entries(rec)) {
          if (k.startsWith("@") || k === "image" || k === "logo" || k === "publisher") {
            continue;
          }
          if (k === "additionalProperty" && Array.isArray(v)) {
            for (const prop of v) {
              if (prop && typeof prop === "object") {
                const p = prop as Record<string, unknown>;
                if (p.name && p.value !== undefined) {
                  pushKv(String(p.name), p.value);
                }
              }
            }
          } else if (k === "offers") {
            pushKv("Price", v);
          } else if (k === "sku" || k === "mpn" || k === "productID") {
            pushKv("Product Code", v);
          } else if (k === "recipeIngredient") {
            pushKv("Ingredients", v);
          } else if (k === "recipeInstructions") {
            pushKv("Instructions", v);
          } else if (k === "cookTime" || k === "totalTime") {
            pushKv("Cooking Time", v);
          } else if (k === "recipeYield") {
            pushKv("Servings", v);
          } else {
            pushKv(k, v);
          }
        }
      }
    } catch {
      // ignore invalid JSON-LD blocks
    }
  });

  return blocks;
}

function extractStructuredBlocks(
  doc: Document,
  isLiveDoc: boolean
): Record<string, string>[] {
  const blocks: Record<string, string>[] = [];
  const seen = new Set<string>();

  const addPair = (k: string, v: string) => {
    const ck = k.replace(/\s+/g, " ").trim();
    const cv = v.replace(/\s+/g, " ").trim();
    if (ck && cv && ck.length <= 80 && !seen.has(ck.toLowerCase())) {
      seen.add(ck.toLowerCase());
      blocks.push({ [ck]: cv.slice(0, 1200) });
    }
  };

  // 1. Definition lists (<dl><dt>Label</dt><dd>Value</dd></dl>)
  doc.querySelectorAll("dl").forEach((dl) => {
    if (!isVisibleInLiveDoc(dl, isLiveDoc) || classifySection(dl, doc) === "sidebar") return;
    dl.querySelectorAll("dt").forEach((dt) => {
      const dd = dt.nextElementSibling;
      if (dd && dd.tagName.toLowerCase() === "dd") {
        addPair(dt.textContent || "", dd.textContent || "");
      }
    });
  });

  // 2. Specification tables (2-column and multi-column key/value rows)
  doc.querySelectorAll("table tr").forEach((tr) => {
    if (
      blocks.length >= 200 ||
      !isVisibleInLiveDoc(tr, isLiveDoc) ||
      classifySection(tr, doc) === "sidebar"
    ) {
      return;
    }
    const cells = tr.querySelectorAll("th, td");
    if (cells.length >= 2) {
      const keyText = cells[0].textContent || "";
      const valText = Array.from(cells)
        .slice(1)
        .map((c) => (c.textContent || "").replace(/\s+/g, " ").trim())
        .filter(Boolean)
        .join(" | ");
      addPair(keyText, valText);
    }
  });

  // 3. Bulleted Label: Value spec lists (<li>Label: Value</li> — common on product & event pages)
  doc.querySelectorAll("li").forEach((li) => {
    if (blocks.length >= 220 || classifySection(li, doc) === "sidebar") return;
    const raw = (li.textContent || "").replace(/\s+/g, " ").trim();
    const m = raw.match(/^([A-Za-z][A-Za-z0-9 /\-()#.&]{1,48})\s*:\s*(.{1,300})$/);
    if (m) {
      addPair(m[1], m[2]);
    }
  });

  // 4. JSON-LD structured product/recipe/event metadata (fills any missing specs!)
  for (const item of extractJsonLdBlocks(doc)) {
    for (const [k, v] of Object.entries(item)) {
      addPair(k, v);
    }
  }

  return blocks;
}

/**
 * Extract multi-row HTML data tables (e.g. price lists, part directories, comparison charts)
 * where each body row represents one entity and columns are defined by <thead> / <th> headers.
 * Deliberately skips 2-column vertical "Label | Value" spec tables on detail pages.
 */
function extractTableRows(
  doc: Document,
  isLiveDoc: boolean,
  pageUrl: string
): Record<string, string>[] {
  const rowsOut: Record<string, string>[] = [];
  const MAX_ROWS = 500;

  for (const table of Array.from(doc.querySelectorAll("table"))) {
    if (rowsOut.length >= MAX_ROWS) break;
    if (!isVisibleInLiveDoc(table, isLiveDoc)) continue;
    const sec = classifySection(table, doc);
    if (sec === "sidebar" || sec === "footer") continue;

    // Identify column headers from <thead> or a first row composed of <th> cells
    let headerRow: Element | null = table.querySelector("thead tr");
    let headerCells: Element[] = headerRow
      ? Array.from(headerRow.querySelectorAll("th, td"))
      : [];
    if (headerCells.length < 2) {
      const firstTr = table.querySelector("tr");
      if (firstTr) {
        const ths = Array.from(firstTr.querySelectorAll("th"));
        if (ths.length >= 2 && ths.length === firstTr.querySelectorAll("th, td").length) {
          headerRow = firstTr;
          headerCells = ths;
        }
      }
    }
    if (!headerRow || headerCells.length < 2) continue;

    const headers = headerCells.map((cell, idx) => {
      const txt = ((isLiveDoc ? (cell as HTMLElement).innerText : cell.textContent) || "")
        .replace(/\s+/g, " ")
        .trim();
      return txt.slice(0, 60) || `Column ${idx + 1}`;
    });

    const bodyRows = Array.from(table.querySelectorAll("tbody tr, tr")).filter(
      (tr) => tr !== headerRow && !tr.closest("thead") && !tr.closest("tfoot")
    );
    // Require at least 2 body rows for 3+ col tables, or 3+ body rows for 2-col tables
    const minBodyRows = headers.length >= 3 ? 2 : 3;
    if (bodyRows.length < minBodyRows) continue;

    for (const tr of bodyRows) {
      if (rowsOut.length >= MAX_ROWS) break;
      if (!isVisibleInLiveDoc(tr, isLiveDoc)) continue;
      const cells = Array.from(tr.querySelectorAll("td, th"));
      if (cells.length < 2) continue;

      const rowObj: Record<string, string> = {};
      let nonEmptyCount = 0;
      let rowHref: string | null = null;
      let rowImg: string | null = null;

      for (let i = 0; i < Math.min(headers.length, cells.length); i++) {
        const cell = cells[i];
        const val = ((isLiveDoc ? (cell as HTMLElement).innerText : cell.textContent) || "")
          .replace(/\s+/g, " ")
          .trim()
          .slice(0, 400);
        if (val) {
          rowObj[headers[i]] = val;
          nonEmptyCount += 1;
        }
        if (!rowHref) {
          const a = cell.querySelector("a[href]");
          if (a) {
            rowHref = resolveHref(a.getAttribute("href") || "", pageUrl);
          }
        }
        if (!rowImg) {
          const img = cell.querySelector("img");
          if (img) {
            rowImg = getImgSrc(img, pageUrl);
          }
        }
      }

      if (nonEmptyCount >= 2) {
        if (rowHref) rowObj["__row_url__"] = rowHref;
        if (rowImg) rowObj["__row_image__"] = rowImg;
        rowsOut.push(rowObj);
      }
    }
  }

  return rowsOut;
}

function extractMainText(doc: Document, isLiveDoc: boolean): string {
  const root = doc.querySelector("main, article, [role='main']") || doc.body;
  if (!root) return "";

  const clone = root.cloneNode(true) as HTMLElement;
  clone
    .querySelectorAll(
      "script, style, noscript, svg, iframe, aside, nav, footer, input[type='password'], [aria-hidden='true']"
    )
    .forEach((node) => node.remove());

  // Preserve heading markers & line breaks so multi-line sections (Ingredients, Specs, OEM)
  // are parsed cleanly across arbitrary website layouts even without ':' colons.
  clone.querySelectorAll("h2, h3").forEach((h) => {
    const htxt = (h.textContent || "").replace(/\s+/g, " ").trim();
    if (htxt && htxt.length <= 60 && !htxt.startsWith("#")) {
      h.insertAdjacentText("afterbegin", "## ");
    }
  });
  if (!isLiveDoc) {
    clone
      .querySelectorAll("h1, h2, h3, h4, p, li, tr, dt, dd, br, div, section")
      .forEach((el) => {
        el.insertAdjacentText("beforebegin", "\n");
      });
  }

  const rawText = ((isLiveDoc ? clone.innerText : clone.textContent) || "")
    .split("\n")
    .map((line) => line.replace(/[ \t]+/g, " ").trim())
    .filter((line) => line.length > 0)
    .join("\n");

  return rawText.slice(0, 24000);
}

function assignHandle(el: Element, counter: { n: number }, isLiveDoc: boolean): string {
  if (isLiveDoc) {
    const existing = el.getAttribute(HANDLE_ATTR);
    if (existing) return existing;
  }
  counter.n += 1;
  const handle = `dl-${counter.n}`;
  if (isLiveDoc) {
    el.setAttribute(HANDLE_ATTR, handle);
  }
  return handle;
}

function resolveHref(rawHref: string, baseUrl: string): string | null {
  try {
    const resolved = new URL(rawHref, baseUrl).toString();
    return /^https?:\/\//i.test(resolved) ? resolved : null;
  } catch {
    return null;
  }
}

const SKIP_IMAGE_RE =
  /(?:logo|favicon|sprite|spacer|pixel|blank|placeholder|no[-_]?image|loading|spinner|badge|rating|star|icon|avatar|flag|\.svg(?:\?|$))/i;

function pickValidImageUrl(raw: string | null | undefined, baseUrl: string): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (!trimmed || trimmed.startsWith("data:") || trimmed.startsWith("blob:")) return null;
  // Handle srcset-like comma lists by grabbing the first URL token
  const firstToken = trimmed.split(",")[0].trim().split(/\s+/)[0];
  const resolved = resolveHref(firstToken, baseUrl);
  if (!resolved || SKIP_IMAGE_RE.test(resolved)) return null;
  return resolved;
}

function getImgSrc(img: Element | null, baseUrl: string): string | null {
  if (!img) return null;
  const attrs = [
    img.getAttribute("data-zoom-image"),
    img.getAttribute("data-large-image"),
    img.getAttribute("data-src"),
    img.getAttribute("data-lazy-src"),
    img.getAttribute("data-original"),
    img.getAttribute("src"),
    img.getAttribute("srcset"),
  ];
  for (const cand of attrs) {
    const valid = pickValidImageUrl(cand, baseUrl);
    if (valid) return valid;
  }
  return null;
}

function extractPrimaryImageUrl(doc: Document, pageUrl: string): string | null {
  // 1. JSON-LD image on Product/Recipe/Event/Book/Article/RealEstateListing
  for (const script of Array.from(doc.querySelectorAll('script[type="application/ld+json"]'))) {
    try {
      const parsed = JSON.parse(script.textContent || "");
      const items = Array.isArray(parsed)
        ? parsed
        : Array.isArray(parsed?.["@graph"])
          ? parsed["@graph"]
          : [parsed];
      for (const item of items) {
        if (!item || typeof item !== "object") continue;
        const rec = item as Record<string, unknown>;
        const rawType = String(rec["@type"] || "");
        if (
          rawType &&
          !/(Product|Recipe|Event|Book|SoftwareApplication|Article|NewsArticle|RealEstateListing|Offer)/i.test(
            rawType
          )
        ) {
          continue;
        }
        const imgField = rec["image"];
        const candidates: string[] = [];
        if (typeof imgField === "string") {
          candidates.push(imgField);
        } else if (Array.isArray(imgField)) {
          // Many stores (e.g. Magento) list thumbnails ascending (75px, 135px, 240px...);
          // prefer a crisp mid/high-res image over tiny 75px thumbnails.
          const ordered = [...imgField].reverse();
          for (const entry of ordered) {
            if (typeof entry === "string") candidates.push(entry);
            else if (entry && typeof entry === "object" && "url" in entry) {
              candidates.push(String((entry as Record<string, unknown>).url || ""));
            }
          }
        } else if (imgField && typeof imgField === "object" && "url" in imgField) {
          candidates.push(String((imgField as Record<string, unknown>).url || ""));
        }
        for (const c of candidates) {
          const valid = pickValidImageUrl(c, pageUrl);
          if (valid) return valid;
        }
      }
    } catch {
      // ignore malformed JSON-LD
    }
  }

  // 2. OpenGraph / Twitter meta image
  const metaImg =
    doc.querySelector('meta[property="og:image:secure_url"]')?.getAttribute("content") ||
    doc.querySelector('meta[property="og:image"]')?.getAttribute("content") ||
    doc.querySelector('meta[name="twitter:image"]')?.getAttribute("content");
  const validMeta = pickValidImageUrl(metaImg, pageUrl);
  if (validMeta) return validMeta;

  // 3. Primary product/item <img> inside main content area
  const root =
    doc.querySelector(
      '.product.media, .product-media, .product-gallery, .gallery-placeholder, main, [role="main"], #maincontent, article'
    ) || doc.body;
  if (root) {
    for (const img of Array.from(root.querySelectorAll("img"))) {
      if (classifySection(img, doc) === "sidebar") continue;
      const w = Number(img.getAttribute("width") || "0");
      const h = Number(img.getAttribute("height") || "0");
      if ((w > 0 && w < 48) || (h > 0 && h < 48)) continue;
      const valid = getImgSrc(img, pageUrl);
      if (valid) return valid;
    }
  }

  return null;
}

function buildSnapshotFromDocument(
  doc: Document,
  pageUrl: string,
  isLiveDoc: boolean
): PageSnapshot {
  const counter = { n: 0 };
  const parsedUrl = new URL(pageUrl);
  const domain = parsedUrl.hostname.replace(/^www\./i, "").toLowerCase();
  const docTitle = (doc.title || "").trim();
  // Prefer the page's primary visible <h1> over a generic site-wide <title> tag
  // (many business/catalog sites reuse the same <title> on every product page!)
  let h1Title = "";
  const h1El =
    doc.querySelector('main h1, article h1, [role="main"] h1, .product h1, h1') || null;
  if (h1El && isVisibleInLiveDoc(h1El, isLiveDoc)) {
    const cand = ((isLiveDoc ? (h1El as HTMLElement).innerText : h1El.textContent) || "")
      .replace(/\s+/g, " ")
      .trim();
    if (cand.length >= 3 && cand.length <= 200) {
      h1Title = cand;
    }
  }
  const title = h1Title || docTitle;
  const metaDesc =
    doc
      .querySelector('meta[name="description"]')
      ?.getAttribute("content")
      ?.trim() || "";

  const searchInputs: InteractiveElement[] = [];
  const navigationLinks: InteractiveElement[] = [];
  const candidateLinks: InteractiveElement[] = [];
  const paginationControls: InteractiveElement[] = [];

  // 1. Search inputs (strictly skip password/hidden inputs)
  doc
    .querySelectorAll(
      'input[type="search"], input[type="text"], input:not([type]), textarea'
    )
    .forEach((el) => {
      if (searchInputs.length >= 6 || !isVisibleInLiveDoc(el, isLiveDoc)) return;
      const input = el as HTMLInputElement;
      const hint = `${input.type} ${input.name} ${input.id} ${input.placeholder} ${input.getAttribute("aria-label") || ""
        }`.toLowerCase();
      if (
        input.type === "search" ||
        /\b(search|find|query|keyword|lookup|filter)\b/.test(hint)
      ) {
        searchInputs.push({
          handle: assignHandle(el, counter, isLiveDoc),
          tag: "input",
          role: input.getAttribute("role") || "searchbox",
          text: "",
          input_type: input.type || "text",
          placeholder: input.placeholder || null,
          aria_label: input.getAttribute("aria-label") || null,
          section: classifySection(el, doc),
          snippet: "",
        });
      }
    });

  // 2. Links categorized into nav, pagination, and content candidates.
  // Scan explicit product/result grids FIRST (before <main>, which in Magento/Shopify wraps
  // left-hand filter sidebars that can have 100+ facet links!).
  const seenNavHrefs = new Set<string>();
  const candidateByHref = new Map<string, InteractiveElement>();
  const primaryContainers = [
    ...Array.from(
      doc.querySelectorAll(
        '.products, .product-list, .product-grid, .search-results, [class*="product-items" i], article'
      )
    ),
    ...Array.from(doc.querySelectorAll('main, [role="main"], #maincontent')),
  ];
  const orderedAnchors: Element[] = [];
  const anchorSeen = new Set<Element>();
  for (const container of primaryContainers) {
    container.querySelectorAll("a[href]").forEach((a) => {
      if (!anchorSeen.has(a)) {
        anchorSeen.add(a);
        orderedAnchors.push(a);
      }
    });
  }
  doc.querySelectorAll("a[href]").forEach((a) => {
    if (!anchorSeen.has(a)) {
      anchorSeen.add(a);
      orderedAnchors.push(a);
    }
  });

  orderedAnchors.forEach((el) => {
    if (!isVisibleInLiveDoc(el, isLiveDoc)) return;
    const rawHref = el.getAttribute("href") || "";
    const href = resolveHref(rawHref, pageUrl);
    if (!href) return;

    const text = (
      (isLiveDoc ? (el as HTMLElement).innerText : el.textContent) || ""
    )
      .replace(/\s+/g, " ")
      .trim();
    const aria = (el.getAttribute("aria-label") || "").trim();
    const titleAttr = (el.getAttribute("title") || "").trim();
    const imgAlt = (el.querySelector("img[alt]")?.getAttribute("alt") || "").trim();
    const className = (el.getAttribute("class") || "").toLowerCase();
    const combinedLabel = `${text} ${aria} ${titleAttr}`.trim() || imgAlt;

    const section = classifySection(el, doc);
    const rel = (el.getAttribute("rel") || "").toLowerCase();

    const inCarouselOrReview = Boolean(
      el.closest(
        '[class*="carousel" i], [class*="slider" i], [class*="gallery" i], [class*="review" i], #reviews'
      )
    );
    const inPaginationContainer = Boolean(
      el.closest(
        '[aria-label*="pag" i], [aria-labelledby*="pag" i], .pagination, .pager, .pages, .pages-items, [class*="paginat" i], [class*="pages-item" i]'
      )
    );
    let samePathPagedHref = false;
    try {
      const targetParsed = new URL(href);
      const normPath = (p: string) =>
        p
          .replace(/\/(?:page\/|page-|p\/)\d+\/?$/i, "")
          .replace(/\/index\/?$/i, "")
          .replace(/\/+$/, "") || "/";
      const hasPagedQuery =
        /[?&](p|page|pg|paged|page_no|pageno|pagenum|pagenumber|offset|start)=\d+/i.test(
          targetParsed.search
        );
      const hasPagedPath = /\/(?:page\/|page-|p\/)\d+\/?$/i.test(targetParsed.pathname);
      samePathPagedHref =
        targetParsed.origin === parsedUrl.origin &&
        normPath(targetParsed.pathname) === normPath(parsedUrl.pathname) &&
        (hasPagedQuery || hasPagedPath);
    } catch {
      samePathPagedHref = false;
    }

    const isDisabledControl =
      el.hasAttribute("disabled") ||
      el.getAttribute("aria-disabled") === "true" ||
      /\b(disabled|is-disabled)\b/.test(className);

    const isPaginationClass =
      /\b(next|pages-item-next|pagination-next|page-next|pager-next|load-more)\b/.test(
        className
      ) || Boolean(el.closest(".pages-item-next, .pagination-next, .next"));

    const isPaginationText =
      /^(next|next page|page next|more results|load more|show more|›|»|>|page \d+|\d+)$/i.test(
        text || aria || titleAttr
      );

    const isPagination =
      !inCarouselOrReview &&
      !isDisabledControl &&
      (rel === "next" ||
        isPaginationClass ||
        samePathPagedHref ||
        (inPaginationContainer && (isPaginationText || Boolean(titleAttr) || Boolean(aria))) ||
        /^(next|next page|page next|more results|load more|›|»)$/i.test(combinedLabel));

    if (isPagination && paginationControls.length < 30) {
      const pgLabel = (titleAttr || aria || text || (isPaginationClass ? "Next" : "")).slice(0, 60);
      const hasJsPageAttr = Array.from(el.attributes).some((attr) =>
        /^(onclick|data-page|data-pg|data-offset|data-index)/i.test(attr.name)
      );
      const isJsOnlyHref =
        hasJsPageAttr ||
        !rawHref ||
        rawHref.trim().startsWith("#") ||
        rawHref.trim().toLowerCase().startsWith("javascript:") ||
        href.split("#")[0] === pageUrl.split("#")[0];
      if (pgLabel || samePathPagedHref) {
        paginationControls.push({
          handle: assignHandle(el, counter, isLiveDoc),
          tag: "a",
          role: "pagination",
          text: pgLabel || "Next",
          href: isJsOnlyHref ? null : href,
          aria_label: aria || titleAttr || null,
          section,
          snippet: "",
        });
      }
      return;
    }

    if (!combinedLabel) return;

    if (section === "nav" || section === "header") {
      if (!seenNavHrefs.has(href) && navigationLinks.length < 30) {
        seenNavHrefs.add(href);
        navigationLinks.push({
          handle: assignHandle(el, counter, isLiveDoc),
          tag: "a",
          role: "navigation",
          text: combinedLabel.slice(0, 100),
          href,
          section,
          snippet: "",
        });
      }
      return;
    }

    // Never let left-hand filter sidebars, footers, or sort/compare/wishlist toolbars
    // crowd out real product cards!
    if (section === "sidebar" || section === "footer") {
      return;
    }
    if (
      el.closest(
        '.toolbar, .toolbar-products, .sorter, .limiter, .modes, [class*="compare" i], [class*="wishlist" i], [class*="share" i], [class*="social" i]'
      )
    ) {
      return;
    }
    if (
      /^(add to cart|add to bag|add to compare|add to wishlist|add to favorites?|compare|wishlist|write a review|be the first to review|skip to (?:main )?content|sort by|grid|list|print|email|share|quick view|view all reviews?)$/i.test(
        combinedLabel
      )
    ) {
      return;
    }

    if (combinedLabel.length < 2) return;

    const card = el.closest("article, li, .card, .product, .product-item, .item, tr, div");
    // Use innerText on live docs so inline <style>/<script> inside product cards never
    // pollutes cardSnippet with raw CSS (e.g. Magento .product-image-container rules).
    const rawCardText = card
      ? (isLiveDoc ? (card as HTMLElement).innerText : card.textContent) || ""
      : "";
    const cardSnippet = rawCardText.replace(/\s+/g, " ").trim().slice(0, 280);
    const cardImageUrl =
      getImgSrc(el.querySelector("img"), pageUrl) ||
      getImgSrc(card?.querySelector("img") || null, pageUrl);

    const existing = candidateByHref.get(href);
    if (existing) {
      // Upgrade generic image/button text ("View Details") when the richer title link for the same URL appears
      const isGeneric = /^(view details?|details?|learn more|shop now|buy now)$/i.test(
        existing.text
      );
      const incomingIsGeneric = /^(view details?|details?|learn more|shop now|buy now)$/i.test(
        combinedLabel
      );
      if (
        (isGeneric && !incomingIsGeneric) ||
        (!incomingIsGeneric && combinedLabel.length > existing.text.length)
      ) {
        existing.text = combinedLabel.slice(0, 160);
      }
      if (cardSnippet.length > existing.snippet.length) {
        existing.snippet = cardSnippet;
      }
      if (!existing.image_url && cardImageUrl) {
        existing.image_url = cardImageUrl;
      }
      return;
    }

    if (candidateLinks.length < 240) {
      const entry: InteractiveElement = {
        handle: assignHandle(el, counter, isLiveDoc),
        tag: "a",
        role: "link",
        text: combinedLabel.slice(0, 160),
        href,
        section,
        snippet: cardSnippet,
        image_url: cardImageUrl,
      };
      candidateByHref.set(href, entry);
      candidateLinks.push(entry);
    }
  });

  // 3. Button-based & href-less JS pagination controls (React / Algolia / Klevu / Shopify / Magento)
  if (paginationControls.length < 30) {
    doc
      .querySelectorAll(
        'button, [role="button"], .pagination a:not([href]), .pages a:not([href]), [aria-label*="pag" i] a:not([href]), [aria-labelledby*="pag" i] a:not([href])'
      )
      .forEach((btn) => {
        if (paginationControls.length >= 30 || !isVisibleInLiveDoc(btn, isLiveDoc)) return;
        if (
          btn.hasAttribute("disabled") ||
          btn.getAttribute("aria-disabled") === "true" ||
          /\b(disabled|is-disabled)\b/i.test(btn.getAttribute("class") || "")
        ) {
          return;
        }
        if (
          btn.closest(
            '[class*="carousel" i], [class*="slider" i], [class*="gallery" i], [class*="review" i], #reviews'
          )
        ) {
          return;
        }
        const text = (
          (isLiveDoc ? (btn as HTMLElement).innerText : btn.textContent) || ""
        )
          .replace(/\s+/g, " ")
          .trim();
        const aria = (btn.getAttribute("aria-label") || "").trim();
        const titleAttr = (btn.getAttribute("title") || "").trim();
        const cls = (btn.getAttribute("class") || "").toLowerCase();
        const label = `${text} ${aria} ${titleAttr}`.trim();
        const inPager = Boolean(
          btn.closest(
            '[aria-label*="pag" i], [aria-labelledby*="pag" i], .pagination, .pager, .pages, .pages-items, [class*="paginat" i]'
          )
        );
        const isNextBtn =
          /^(load more|show more|view more|more results|next|next page|page next|›|»)$/i.test(
            label
          ) ||
          (inPager && (/\bnext\b/i.test(label) || /\bnext\b/.test(cls)));
        if (isNextBtn) {
          paginationControls.push({
            handle: assignHandle(btn, counter, isLiveDoc),
            tag: btn.tagName.toLowerCase(),
            role: "pagination",
            text: (titleAttr || aria || text || "Next").slice(0, 60),
            href: null,
            aria_label: aria || titleAttr || null,
            section: classifySection(btn, doc),
            snippet: "",
          });
        }
      });
  }

  // Prioritize explicit "Next" / "Load More" controls first so they are never truncated
  paginationControls.sort((a, b) => {
    const score = (c: InteractiveElement) => {
      const lbl = `${c.text} ${c.aria_label || ""}`.toLowerCase();
      if (/\b(prev|previous|first)\b|[‹«]/.test(lbl)) return 3;
      if (/\b(next|more)\b|[›»]/.test(lbl)) return 0;
      return 1;
    };
    return score(a) - score(b);
  });
  if (paginationControls.length > 20) {
    paginationControls.length = 20;
  }

  const mainText = extractMainText(doc, isLiveDoc);
  const structuredBlocks = extractStructuredBlocks(doc, isLiveDoc);
  const tableRows = extractTableRows(doc, isLiveDoc, pageUrl);
  const pathLower = parsedUrl.pathname.toLowerCase();
  const hasQueryParam = /[?&](q|query|search|s|keyword)=/i.test(parsedUrl.search);
  const isSearchUrl = hasQueryParam || /search|catalogsearch/i.test(pathLower);
  const isCategoryUrl =
    /\/(category|categories|collection|collections|catalog|catalogue|department|departments|archive|tag)\b/i.test(
      pathLower
    );

  // Detect real e-commerce/recipe/event detail pages via JSON-LD @type (e.g., Magento/partsasap.com)
  const hasDetailJsonLd = Array.from(
    doc.querySelectorAll('script[type="application/ld+json"]')
  ).some((script) =>
    /"@type"\s*:\s*"?(Product|Recipe|Event|Book|SoftwareApplication|Article|NewsArticle|RealEstateListing)"?/i.test(
      script.textContent || ""
    )
  );

  let pageHint: PageKind = "unknown";
  if (isSearchUrl || isCategoryUrl) {
    pageHint = "listing";
  } else if (hasDetailJsonLd) {
    pageHint = "detail";
  } else if (pathLower === "/" || pathLower === "" || pathLower.endsWith("/index.html")) {
    pageHint = "home";
  } else if (paginationControls.length > 0) {
    pageHint = "listing";
  } else if (structuredBlocks.length >= 3 && mainText.length >= 120) {
    pageHint = "detail";
  } else if (candidateLinks.length >= 8) {
    pageHint = "listing";
  } else if (mainText.length >= 120 || structuredBlocks.length >= 2) {
    pageHint = "detail";
  }

  const mainCardLinksCount = candidateLinks.filter((l) => l.section === "main").length;
  const hasTallScrollableListing =
    isLiveDoc &&
    pageHint === "listing" &&
    paginationControls.length === 0 &&
    mainCardLinksCount >= 6 &&
    (doc.documentElement?.scrollHeight || 0) > window.innerHeight * 1.35;

  const hasInfiniteScroll = Boolean(
    doc.querySelector('[data-infinite-scroll], .infinite-scroll, [aria-busy="true"]') ||
      hasTallScrollableListing
  );

  const primaryImageUrl = extractPrimaryImageUrl(doc, pageUrl);

  return {
    url: pageUrl,
    domain,
    title,
    meta_description: metaDesc,
    image_url: primaryImageUrl,
    page_hint: pageHint,
    search_inputs: searchInputs,
    navigation_links: navigationLinks,
    candidate_links: candidateLinks,
    pagination_controls: paginationControls,
    main_text: mainText,
    structured_blocks: structuredBlocks,
    table_rows: tableRows,
    has_infinite_scroll: hasInfiniteScroll,
    detected_blocker: detectBlocker(doc, isLiveDoc),
  };
}

function capturePageSnapshot(): PageSnapshot {
  return buildSnapshotFromDocument(document, window.location.href, true);
}

// Adaptive batch concurrency (starts fast at 8; auto-throttles down to 3 if site shows 429/503)
let adaptiveFetchConcurrency = 8;

function sleepDelay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Ultra-fast same-origin page fetch (~30-150ms vs ~3500ms full tab load) with automatic
 * retry on transient 502/503/504/429/timeout blips and adaptive throttling.
 * Returns `needsTabFallback: true` if the page looks like an empty JS SPA shell
 * so the service worker automatically opens it in a background/live tab instead.
 */
async function fastFetchSnapshot(
  targetUrl: string,
  expectListing = false
): Promise<{
  ok: boolean;
  snapshot?: PageSnapshot;
  needsTabFallback?: boolean;
  error?: string;
}> {
  try {
    const targetOrigin = new URL(targetUrl).origin;
    if (targetOrigin !== window.location.origin) {
      return { ok: false, needsTabFallback: true };
    }

    let resp: Response | null = null;
    for (let attempt = 0; attempt < 3; attempt++) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 14_000);
      try {
        resp = await fetch(targetUrl, {
          credentials: "include",
          redirect: "follow",
          signal: controller.signal,
        });
      } catch {
        clearTimeout(timer);
        if (attempt < 2) {
          adaptiveFetchConcurrency = Math.max(3, adaptiveFetchConcurrency - 2);
          await sleepDelay(600 * (attempt + 1) + Math.floor(Math.random() * 250));
          continue;
        }
        return { ok: false, needsTabFallback: true, error: "Network/timeout during fast fetch." };
      } finally {
        clearTimeout(timer);
      }

      // Transient overload or rate-limit -> throttle concurrency & retry politely
      if (resp.status === 429 || resp.status === 502 || resp.status === 503 || resp.status === 504) {
        adaptiveFetchConcurrency = Math.max(2, Math.min(adaptiveFetchConcurrency - 2, 3));
        if (attempt < 2) {
          const retryAfter = Number(resp.headers.get("Retry-After") || "0");
          const waitMs =
            retryAfter > 0 && retryAfter <= 8
              ? retryAfter * 1000
              : 1000 * (attempt + 1) + Math.floor(Math.random() * 400);
          await sleepDelay(waitMs);
          continue;
        }
      }
      break;
    }

    if (!resp) {
      return { ok: false, needsTabFallback: true, error: "No HTTP response." };
    }

    if (resp.status === 429) {
      return {
        ok: true,
        snapshot: {
          url: targetUrl,
          domain: new URL(targetUrl).hostname.replace(/^www\./i, "").toLowerCase(),
          title: "Rate Limited",
          meta_description: "",
          page_hint: "unknown",
          search_inputs: [],
          navigation_links: [],
          candidate_links: [],
          pagination_controls: [],
          main_text: "",
          structured_blocks: [],
          has_infinite_scroll: false,
          detected_blocker: "rate_limit",
        },
      };
    }
    if (!resp.ok) {
      // Only skip live-tab fallback for truly permanent 404/410/500 errors; transient 502/503/504
      // were already retried above and can still fall back cleanly if needed.
      const isPermanentError = resp.status === 404 || resp.status === 410 || resp.status === 500;
      return {
        ok: false,
        needsTabFallback: !isPermanentError,
        error: `HTTP ${resp.status}`,
      };
    }

    const contentType = (resp.headers.get("content-type") || "").toLowerCase();
    if (!contentType.includes("text/html")) {
      return { ok: false, needsTabFallback: true };
    }

    const html = await resp.text();
    const parser = new DOMParser();
    const doc = parser.parseFromString(html, "text/html");
    // CRITICAL: Strip <style>, <noscript>, <svg>, and non-JSON-LD <script> tags BEFORE
    // reading any textContent! Stores like Magento embed <style> inside product card <a>
    // tags, which otherwise pollutes link.text & snippets with 160+ chars of raw CSS.
    doc
      .querySelectorAll('style, noscript, svg, script:not([type="application/ld+json"])')
      .forEach((node) => node.remove());
    const finalUrl = resp.url || targetUrl;
    const snapshot = buildSnapshotFromDocument(doc, finalUrl, false);

    // If HTML is a thin client-rendered JS SPA shell (only nav/footer boilerplate, no real main
    // content or main-section links), fall back cleanly to loading in the real active Chrome tab.
    const mainSectionLinks = snapshot.candidate_links.filter(
      (l) => l.section === "main"
    ).length;
    const looksLikeLoadingShell =
      /\b(loading\.\.\.|please wait|enable javascript)\b/i.test(snapshot.main_text) &&
      snapshot.main_text.length < 400;

    if (expectListing) {
      // Stricter SPA check for search/pagination pages: must actually contain real product
      // cards in the SSR HTML (not just empty filter boilerplate), otherwise fall back to
      // rendering the page in the live Chrome tab.
      const productLikeLinks = snapshot.candidate_links.filter(
        (l) => l.section === "main" && l.text.trim().length >= 8
      ).length;
      const hasListingContent =
        snapshot.detected_blocker !== "none" ||
        (!looksLikeLoadingShell && productLikeLinks >= 4);
      if (!hasListingContent) {
        return { ok: false, needsTabFallback: true };
      }
      // Trim navigation links on Page 2+ listings to keep batch uploads compact
      snapshot.navigation_links = [];
      return { ok: true, snapshot };
    }

    const hasRichContent =
      snapshot.detected_blocker !== "none" ||
      (!looksLikeLoadingShell &&
        (snapshot.structured_blocks.length >= 1 ||
          (snapshot.table_rows?.length || 0) >= 2 ||
          mainSectionLinks >= 2 ||
          snapshot.main_text.length >= 300));

    if (!hasRichContent) {
      return { ok: false, needsTabFallback: true };
    }

    // Trim unused nav/card links on detail pages (~80% smaller upload payload per batch!)
    if (snapshot.page_hint === "detail") {
      snapshot.navigation_links = [];
      snapshot.candidate_links = snapshot.candidate_links.slice(0, 6);
      snapshot.main_text = snapshot.main_text.slice(0, 16000);
    }

    return { ok: true, snapshot };
  } catch {
    return { ok: false, needsTabFallback: true };
  }
}

function executeActionInPage(action: NextAction): {
  ok: boolean;
  navigated?: boolean;
  targetUrl?: string;
  error?: string;
} {
  if (action.action_type === "scroll") {
    const targetY = Math.max(
      document.documentElement?.scrollHeight || 0,
      document.body?.scrollHeight || 0,
      window.scrollY + Math.round(window.innerHeight * 1.2)
    );
    window.scrollTo({ top: targetY, behavior: "smooth" });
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
        const submitBtn = form.querySelector<HTMLElement>(
          'button[type="submit"], input[type="submit"], button'
        );
        if (submitBtn) submitBtn.click();
        else form.submit();
      }
      return { ok: true, navigated: true };
    }

    // Modern React/SPA search bars often have a sibling search icon button without a <form>
    const wrapper = input.parentElement?.parentElement || input.parentElement;
    const siblingBtn = wrapper?.querySelector<HTMLElement>(
      'button[type="submit"], button[aria-label*="search" i], button[class*="search" i]'
    );
    if (siblingBtn && siblingBtn !== input) {
      siblingBtn.click();
    }

    input.dispatchEvent(
      new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, bubbles: true })
    );
    input.dispatchEvent(
      new KeyboardEvent("keypress", { key: "Enter", code: "Enter", keyCode: 13, bubbles: true })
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
    if (el instanceof HTMLAnchorElement) {
      const rawAttr = (el.getAttribute("href") || "").trim();
      const hasJsClickAttr = Array.from(el.attributes).some((attr) =>
        /^(onclick|data-page|data-pg|data-offset|data-index)/i.test(attr.name)
      );
      const isRealLink =
        !hasJsClickAttr &&
        rawAttr.length > 0 &&
        !rawAttr.startsWith("#") &&
        !rawAttr.toLowerCase().startsWith("javascript:") &&
        el.href.split("#")[0] !== window.location.href.split("#")[0];
      if (isRealLink && el.href) {
        return { ok: true, targetUrl: el.href };
      }
    }
    el.click();
    return { ok: true, navigated: true };
  }

  return { ok: true };
}

async function runWithConcurrency<T, R>(
  items: T[],
  limit: number,
  worker: (item: T) => Promise<R>
): Promise<R[]> {
  const results = new Array<R>(items.length);
  let nextIdx = 0;
  const runners = Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (nextIdx < items.length) {
      const idx = nextIdx++;
      results[idx] = await worker(items[idx]);
    }
  });
  await Promise.all(runners);
  return results;
}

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

    if (message.type === "CONTENT_FAST_FETCH") {
      void fastFetchSnapshot(message.url, Boolean(message.expectListing)).then(sendResponse);
      return true;
    }

    if (message.type === "CONTENT_FAST_FETCH_BATCH") {
      const listingSet = new Set(message.listingUrls || []);
      void runWithConcurrency(message.urls, adaptiveFetchConcurrency, async (url) => ({
        url,
        ...(await fastFetchSnapshot(url, listingSet.has(url))),
      })).then((results) => sendResponse({ ok: true, results }));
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
