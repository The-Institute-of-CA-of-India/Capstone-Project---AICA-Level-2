import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ChevronUp, ChevronDown } from "lucide-react";
import { useLetterhead } from "@/lib/letterhead/context";
import { PAGE_DIMENSIONS } from "@/lib/letterhead/defaults";
import { INSERT_BODY_HTML_EVENT } from "@/lib/letterhead/customize";
import { LetterheadPage } from "./LetterheadPage";
import { DocumentToolbar } from "./DocumentToolbar";

const MM_TO_PX = 96 / 25.4; // ~3.7795
const ZOOM_KEY = "letterhead-editor-zoom";
const ZOOM_LEVELS = [0.5, 0.75, 1, 1.25, 1.5, 2];

function sanitizePasted(html: string): string {
  // Strip <script>/<style>, and Word/Google-doc noise. Keep semantic tags.
  const tmp = document.createElement("div");
  tmp.innerHTML = html;
  tmp.querySelectorAll("script, style, meta, link, title").forEach((n) => n.remove());
  // Remove class/id/dir/lang attrs that carry vendor styling.
  tmp.querySelectorAll<HTMLElement>("*").forEach((el) => {
    el.removeAttribute("class");
    el.removeAttribute("id");
    el.removeAttribute("dir");
    el.removeAttribute("lang");
    // Strip color:currentColor sentinels and background:transparent noise.
    const s = el.getAttribute("style");
    if (s) {
      const cleaned = s
        .split(";")
        .map((p) => p.trim())
        .filter((p) => {
          if (!p) return false;
          const [k, v] = p.split(":").map((x) => x.trim().toLowerCase());
          if (!k || !v) return false;
          // Drop MSO / vendor prefixed and layout-breaking rules.
          if (k.startsWith("mso-") || k.startsWith("-webkit-") || k.startsWith("-moz-")) return false;
          if (k === "position" || k === "float" || k === "clear") return false;
          if (k === "font-family" && v.includes("calibri")) return false;
          return true;
        })
        .join("; ");
      if (cleaned) el.setAttribute("style", cleaned);
      else el.removeAttribute("style");
    }
  });
  return tmp.innerHTML;
}

export function DocumentCanvas() {
  const { template, documentBody, setDocumentBody, headerLocked, footerLocked } = useLetterhead();
  const editorRef = useRef<HTMLDivElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const [zoom, setZoom] = useState<number>(() => {
    if (typeof window === "undefined") return 1;
    const raw = window.localStorage.getItem(ZOOM_KEY);
    const n = raw ? Number(raw) : 1;
    return ZOOM_LEVELS.includes(n) ? n : 1;
  });
  const [editorHeightPx, setEditorHeightPx] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);

  // Persist zoom
  useEffect(() => {
    try {
      window.localStorage.setItem(ZOOM_KEY, String(zoom));
    } catch {
      /* ignore */
    }
  }, [zoom]);

  // Compute effective body content height in px per virtual page.
  const dims = PAGE_DIMENSIONS[template.pageSetup.size];
  const portrait = template.pageSetup.orientation === "portrait";
  const pageH_mm = portrait ? dims.h : dims.w;
  const bodyH_mm = Math.max(
    40,
    pageH_mm -
      template.pageSetup.margins.top -
      template.pageSetup.margins.bottom -
      template.pageSetup.headerHeight -
      template.pageSetup.footerHeight -
      16, // paddings baked into <LetterheadPage/>'s body cell (py-4 = 16px ~ 4mm)
  );
  const bodyH_px = Math.round(bodyH_mm * MM_TO_PX);

  const pageCount = Math.max(1, Math.ceil(editorHeightPx / bodyH_px) || 1);

  // Load initial HTML only once — avoid clobbering the caret on every keystroke.
  useEffect(() => {
    const el = editorRef.current;
    if (!el) return;
    if (el.innerHTML === "") {
      el.innerHTML = documentBody || "<p>Start typing your document…</p>";
    }
    try {
      document.execCommand("styleWithCSS", false, "true");
    } catch {
      /* ignore */
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const commit = useCallback(() => {
    const el = editorRef.current;
    if (!el) return;
    setDocumentBody(el.innerHTML);
  }, [setDocumentBody]);

  // Listen for Customize panel body-inserts. Places the HTML at the current
  // caret (if inside the editor) or appends to the end. The snippet is
  // already wrapped in a contenteditable=false protected block.
  useEffect(() => {
    const handler = (e: Event) => {
      const detail = (e as CustomEvent<{ html: string }>).detail;
      const html = detail?.html;
      const el = editorRef.current;
      if (!html || !el) return;
      const sel = window.getSelection();
      const withinEditor =
        sel && sel.rangeCount > 0 && el.contains(sel.anchorNode);
      if (withinEditor) {
        el.focus();
        document.execCommand("insertHTML", false, html);
      } else {
        el.insertAdjacentHTML("beforeend", html);
      }
      commit();
    };
    window.addEventListener(INSERT_BODY_HTML_EVENT, handler);
    return () => window.removeEventListener(INSERT_BODY_HTML_EVENT, handler);
  }, [commit]);

  // Track editor content height for page counting.
  useLayoutEffect(() => {
    const el = editorRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      setEditorHeightPx(el.scrollHeight);
    });
    ro.observe(el);
    setEditorHeightPx(el.scrollHeight);
    return () => ro.disconnect();
  }, []);

  // Update "current page" based on scroll position within the scroll container.
  useEffect(() => {
    const sc = scrollRef.current;
    const ed = editorRef.current;
    if (!sc || !ed) return;
    const onScroll = () => {
      const edRect = ed.getBoundingClientRect();
      const scRect = sc.getBoundingClientRect();
      const relTop = (scRect.top + scRect.height / 3 - edRect.top) / zoom;
      const p = Math.max(1, Math.min(pageCount, Math.floor(relTop / bodyH_px) + 1));
      setCurrentPage(p);
    };
    sc.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => sc.removeEventListener("scroll", onScroll);
  }, [pageCount, bodyH_px, zoom]);

  // Sanitize pasted content so external formatting doesn't break the editor.
  const onPaste = useCallback(
    (e: React.ClipboardEvent<HTMLDivElement>) => {
      e.preventDefault();
      const dt = e.clipboardData;
      const html = dt.getData("text/html");
      const text = dt.getData("text/plain");
      if (html) {
        const clean = sanitizePasted(html);
        document.execCommand("insertHTML", false, clean);
      } else if (text) {
        // Preserve paragraphs on plain-text paste.
        const escaped = text
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;");
        const asHtml = escaped
          .split(/\n{2,}/)
          .map((p) => `<p>${p.replace(/\n/g, "<br/>")}</p>`)
          .join("");
        document.execCommand("insertHTML", false, asHtml);
      }
      commit();
    },
    [commit],
  );

  const goToPage = useCallback(
    (n: number) => {
      const sc = scrollRef.current;
      const ed = editorRef.current;
      if (!sc || !ed) return;
      const target = Math.max(1, Math.min(pageCount, n));
      const edRect = ed.getBoundingClientRect();
      const scRect = sc.getBoundingClientRect();
      const currentOffset = edRect.top - scRect.top;
      const delta = (target - 1) * bodyH_px * zoom - 12;
      sc.scrollBy({ top: currentOffset + delta - 24, behavior: "smooth" });
    },
    [pageCount, bodyH_px, zoom],
  );

  const pageBreakOverlays = useMemo(() => {
    const nodes: React.ReactElement[] = [];
    for (let i = 1; i < pageCount; i++) {
      nodes.push(
        <div key={i} className="doc-page-break" style={{ top: `${i * bodyH_px}px` }}>
          <span>Page {i + 1}</span>
        </div>,
      );
    }
    return nodes;
  }, [pageCount, bodyH_px]);

  return (
    <div className="relative flex flex-1 flex-col overflow-hidden bg-surface-muted">
      <DocumentToolbar editorRef={editorRef} onChange={commit} zoom={zoom} onZoomChange={setZoom} />
      <div ref={scrollRef} className="flex-1 overflow-auto p-8">
        <div
          className="mx-auto flex justify-center"
          style={{
            transform: `scale(${zoom})`,
            transformOrigin: "top center",
            // reserve vertical space for the scaled child so scrolling works
            width: "fit-content",
            paddingBottom: `${(zoom - 1) * (editorHeightPx + 400)}px`,
          }}
        >
          <LetterheadPage
            template={template}
            headerLocked={headerLocked}
            footerLocked={footerLocked}
          >
            <div className="relative">
              {pageBreakOverlays}
              <div
                ref={editorRef}
                contentEditable
                suppressContentEditableWarning
                onInput={commit}
                onBlur={commit}
                onPaste={onPaste}
                spellCheck
                className="doc-body relative z-0 min-h-[150mm] whitespace-pre-wrap"
                style={{ minHeight: `${bodyH_px}px` }}
              />
            </div>
          </LetterheadPage>
        </div>
      </div>

      {/* Floating page navigator */}
      <div className="pointer-events-none absolute bottom-4 right-4 z-20 flex">
        <div className="pointer-events-auto flex items-center gap-1 rounded-full border border-border bg-surface/95 px-2 py-1 text-xs shadow-panel backdrop-blur">
          <button
            type="button"
            title="Previous page"
            aria-label="Previous page"
            className="flex h-6 w-6 items-center justify-center rounded-full text-muted-foreground hover:bg-muted disabled:opacity-40"
            onClick={() => goToPage(currentPage - 1)}
            disabled={currentPage <= 1}
          >
            <ChevronUp className="h-3.5 w-3.5" />
          </button>
          <span className="min-w-[70px] text-center tabular-nums text-foreground">
            Page {currentPage} / {pageCount}
          </span>
          <button
            type="button"
            title="Next page"
            aria-label="Next page"
            className="flex h-6 w-6 items-center justify-center rounded-full text-muted-foreground hover:bg-muted disabled:opacity-40"
            onClick={() => goToPage(currentPage + 1)}
            disabled={currentPage >= pageCount}
          >
            <ChevronDown className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
