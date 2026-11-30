import { useEffect, useState, type ReactNode } from "react";
import {
  Bold,
  Italic,
  Underline,
  Strikethrough,
  AlignLeft,
  AlignCenter,
  AlignRight,
  AlignJustify,
  List,
  ListOrdered,
  Indent,
  Outdent,
  Highlighter,
  Baseline,
  Paintbrush,
  Undo2,
  Redo2,
} from "lucide-react";
import { FONT_FAMILIES, FONT_FAMILY_LABELS } from "@/lib/letterhead/defaults";
import type { FontFamilyKey } from "@/lib/letterhead/types";

type Props = {
  editorRef: React.RefObject<HTMLDivElement | null>;
  onChange: () => void;
  zoom: number;
  onZoomChange: (z: number) => void;
};

const ZOOM_LEVELS = [0.5, 0.75, 1, 1.25, 1.5, 2];

const FONT_SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36, 48, 72];
const LINE_SPACINGS = [
  { label: "1.0", value: "1" },
  { label: "1.15", value: "1.15" },
  { label: "1.5", value: "1.5" },
  { label: "2.0", value: "2" },
  { label: "2.5", value: "2.5" },
  { label: "3.0", value: "3" },
];
const PARA_SPACINGS = [
  { label: "0", value: "0" },
  { label: "4", value: "4px" },
  { label: "8", value: "8px" },
  { label: "12", value: "12px" },
  { label: "16", value: "16px" },
  { label: "24", value: "24px" },
];

const HEADING_BLOCKS = [
  { label: "Body", value: "P" },
  { label: "Heading 1", value: "H1" },
  { label: "Heading 2", value: "H2" },
  { label: "Heading 3", value: "H3" },
];

const HEADING_STYLES = [
  { label: "Default", value: "" },
  { label: "Professional Blue", value: "professional-blue" },
  { label: "Minimal", value: "minimal" },
  { label: "Corporate", value: "corporate" },
];

const LIST_STYLES = [
  { label: "Classic", value: "" },
  { label: "Modern", value: "modern" },
  { label: "Corporate", value: "corporate" },
];

const DOC_THEMES = [
  { label: "None", value: "" },
  { label: "Blue Corporate", value: "blue" },
  { label: "Green Audit", value: "green" },
  { label: "Minimal Black", value: "black" },
  { label: "Society", value: "society" },
  { label: "Executive", value: "executive" },
];

function focusEditor(ref: Props["editorRef"]) {
  const el = ref.current;
  if (!el) return;
  // Ensure the editor has focus so execCommand affects its selection.
  if (document.activeElement !== el && !el.contains(document.activeElement)) {
    el.focus();
    // Place caret at end if there's no selection inside.
    const sel = window.getSelection();
    if (sel && sel.rangeCount === 0) {
      const range = document.createRange();
      range.selectNodeContents(el);
      range.collapse(false);
      sel.addRange(range);
    }
  }
}

function exec(cmd: string, value?: string) {
  document.execCommand(cmd, false, value);
}

function getSelectedBlocks(editor: HTMLElement): HTMLElement[] {
  const sel = window.getSelection();
  if (!sel || sel.rangeCount === 0) return [];
  const range = sel.getRangeAt(0);
  const walker = document.createTreeWalker(editor, NodeFilter.SHOW_ELEMENT, {
    acceptNode: (n) => {
      const tag = (n as HTMLElement).tagName;
      return /^(P|DIV|LI|H[1-6]|BLOCKQUOTE)$/.test(tag)
        ? NodeFilter.FILTER_ACCEPT
        : NodeFilter.FILTER_SKIP;
    },
  });
  const blocks: HTMLElement[] = [];
  let node: Node | null = walker.currentNode;
  while ((node = walker.nextNode())) {
    const el = node as HTMLElement;
    if (range.intersectsNode(el)) blocks.push(el);
  }
  if (blocks.length === 0) {
    // Fallback: nearest block ancestor of the caret.
    let n: Node | null = range.startContainer;
    while (n && n !== editor) {
      if (n.nodeType === 1 && /^(P|DIV|LI|H[1-6]|BLOCKQUOTE)$/.test((n as HTMLElement).tagName)) {
        blocks.push(n as HTMLElement);
        break;
      }
      n = n.parentNode;
    }
    if (blocks.length === 0) blocks.push(editor);
  }
  return blocks;
}

function BtnGroup({ children }: { children: ReactNode }) {
  return <div className="flex items-center gap-0.5 border-r border-border pr-1.5 mr-1.5 last:border-r-0 last:pr-0 last:mr-0">{children}</div>;
}

function IconBtn({
  onClick,
  title,
  active,
  children,
}: {
  onClick: () => void;
  title: string;
  active?: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      title={title}
      onMouseDown={(e) => e.preventDefault()}
      onClick={onClick}
      className={`flex h-7 w-7 items-center justify-center rounded-md text-muted-foreground hover:bg-muted ${
        active ? "bg-accent text-accent-foreground" : ""
      }`}
    >
      {children}
    </button>
  );
}

export function DocumentToolbar({ editorRef, onChange, zoom, onZoomChange }: Props) {
  const [tick, setTick] = useState(0);
  const [font, setFont] = useState<FontFamilyKey>("sans");
  const [size, setSize] = useState<number>(11);
  const [color, setColor] = useState("#111111");
  const [highlight, setHighlight] = useState("#fff59d");
  const [painter, setPainter] = useState<
    | { inline: Record<string, string>; block: Record<string, string>; sticky: boolean }
    | null
  >(null);

  // Rerender active-state on selection change.
  useEffect(() => {
    const h = () => setTick((n) => n + 1);
    document.addEventListener("selectionchange", h);
    return () => document.removeEventListener("selectionchange", h);
  }, []);

  // Format painter: capture formatting from current selection, apply on next selection.
  const capturePainter = (sticky: boolean) => {
    const editor = editorRef.current;
    const sel = window.getSelection();
    if (!editor || !sel || sel.rangeCount === 0) return;
    const anchor = sel.anchorNode;
    const startEl = (anchor?.nodeType === 3 ? anchor.parentElement : (anchor as HTMLElement | null));
    if (!startEl || !editor.contains(startEl)) return;
    const cs = window.getComputedStyle(startEl);
    const inline: Record<string, string> = {
      fontFamily: cs.fontFamily,
      fontSize: cs.fontSize,
      fontWeight: cs.fontWeight,
      fontStyle: cs.fontStyle,
      textDecoration: cs.textDecorationLine || "",
      color: cs.color,
    };
    let block: HTMLElement | null = startEl;
    while (
      block &&
      block !== editor &&
      !/^(P|DIV|LI|H[1-6]|BLOCKQUOTE)$/.test(block.tagName)
    ) {
      block = block.parentElement;
    }
    const bcs = block ? window.getComputedStyle(block) : cs;
    const blockStyle: Record<string, string> = {
      textAlign: bcs.textAlign,
      lineHeight: bcs.lineHeight,
      marginBottom: bcs.marginBottom,
    };
    setPainter({ inline, block: blockStyle, sticky });
  };

  useEffect(() => {
    if (!painter) return;
    const editor = editorRef.current;
    if (!editor) return;
    editor.style.cursor = "copy";
    const onUp = () => {
      // Defer so the browser finalizes the selection first.
      setTimeout(() => {
        const sel = window.getSelection();
        if (!sel || sel.rangeCount === 0) return;
        const range = sel.getRangeAt(0);
        if (!editor.contains(range.commonAncestorContainer)) return;
        if (!range.collapsed) {
          try {
            const span = document.createElement("span");
            Object.assign(span.style, painter.inline);
            const contents = range.extractContents();
            span.appendChild(contents);
            range.insertNode(span);
            const r = document.createRange();
            r.selectNodeContents(span);
            sel.removeAllRanges();
            sel.addRange(r);
          } catch {
            /* ignore */
          }
        }
        const blocks = getSelectedBlocks(editor);
        blocks.forEach((b) => Object.assign(b.style, painter.block));
        onChange();
        if (!painter.sticky) setPainter(null);
      }, 0);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPainter(null);
    };
    editor.addEventListener("mouseup", onUp);
    document.addEventListener("keydown", onKey);
    return () => {
      editor.removeEventListener("mouseup", onUp);
      document.removeEventListener("keydown", onKey);
      editor.style.cursor = "";
    };
  }, [painter, editorRef, onChange]);

  const isActive = (cmd: string) => {
    try {
      return document.queryCommandState(cmd);
    } catch {
      return false;
    }
  };

  const run = (fn: () => void) => {
    focusEditor(editorRef);
    fn();
    onChange();
    setTick((n) => n + 1);
  };

  const applyBlockStyle = (style: Partial<CSSStyleDeclaration>) => {
    const editor = editorRef.current;
    if (!editor) return;
    focusEditor(editorRef);
    const blocks = getSelectedBlocks(editor);
    blocks.forEach((b) => Object.assign(b.style, style));
    onChange();
    setTick((n) => n + 1);
  };

  // Keep suppressed variable warning
  void tick;

  return (
    <div className="flex flex-wrap items-center gap-1 border-b bg-surface px-2 py-1.5 text-xs">
      <BtnGroup>
        <IconBtn title="Undo (Ctrl+Z)" onClick={() => run(() => exec("undo"))}>
          <Undo2 className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn title="Redo (Ctrl+Shift+Z)" onClick={() => run(() => exec("redo"))}>
          <Redo2 className="h-3.5 w-3.5" />
        </IconBtn>
        <button
          type="button"
          title={
            painter
              ? "Format painter active — select text to apply (Esc to cancel, double-click to keep on)"
              : "Format painter — copy formatting (double-click to keep on)"
          }
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => (painter ? setPainter(null) : capturePainter(false))}
          onDoubleClick={() => capturePainter(true)}
          className={`flex h-7 w-7 items-center justify-center rounded-md text-muted-foreground hover:bg-muted ${
            painter ? "bg-accent text-accent-foreground" : ""
          }`}
        >
          <Paintbrush className="h-3.5 w-3.5" />
        </button>
      </BtnGroup>
      <BtnGroup>
        <select
          title="Font family"
          value={font}
          onChange={(e) => {
            const key = e.target.value as FontFamilyKey;
            setFont(key);
            run(() => exec("fontName", FONT_FAMILIES[key]));
          }}
          onMouseDown={(e) => e.stopPropagation()}
          className="h-7 w-32 rounded-md border border-border bg-surface px-1 text-xs"
        >
          {(Object.keys(FONT_FAMILY_LABELS) as FontFamilyKey[]).map((k) => (
            <option key={k} value={k} style={{ fontFamily: FONT_FAMILIES[k] }}>
              {FONT_FAMILY_LABELS[k]}
            </option>
          ))}
        </select>
        <select
          title="Font size (pt)"
          value={size}
          onChange={(e) => {
            const pt = Number(e.target.value);
            setSize(pt);
            // Apply via inline span so we control pt units (execCommand fontSize only takes 1-7).
            run(() => {
              const editor = editorRef.current;
              if (!editor) return;
              const sel = window.getSelection();
              if (!sel || sel.rangeCount === 0 || sel.isCollapsed) {
                editor.style.fontSize = `${pt}pt`;
                return;
              }
              exec("fontSize", "7");
              // Convert the temporary size=7 font tags into pt spans.
              editor.querySelectorAll('font[size="7"]').forEach((f) => {
                const span = document.createElement("span");
                span.style.fontSize = `${pt}pt`;
                while (f.firstChild) span.appendChild(f.firstChild);
                f.replaceWith(span);
              });
            });
          }}
          onMouseDown={(e) => e.stopPropagation()}
          className="h-7 w-14 rounded-md border border-border bg-surface px-1 text-xs"
        >
          {FONT_SIZES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </BtnGroup>

      <BtnGroup>
        <IconBtn title="Bold (Ctrl+B)" active={isActive("bold")} onClick={() => run(() => exec("bold"))}>
          <Bold className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn title="Italic (Ctrl+I)" active={isActive("italic")} onClick={() => run(() => exec("italic"))}>
          <Italic className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn
          title="Underline (Ctrl+U)"
          active={isActive("underline")}
          onClick={() => run(() => exec("underline"))}
        >
          <Underline className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn
          title="Strikethrough"
          active={isActive("strikeThrough")}
          onClick={() => run(() => exec("strikeThrough"))}
        >
          <Strikethrough className="h-3.5 w-3.5" />
        </IconBtn>
      </BtnGroup>

      <BtnGroup>
        <label
          title="Font color"
          className="relative flex h-7 w-7 cursor-pointer items-center justify-center rounded-md text-muted-foreground hover:bg-muted"
        >
          <Baseline className="h-3.5 w-3.5" />
          <span
            className="absolute bottom-0.5 left-1 right-1 h-1 rounded-sm"
            style={{ background: color }}
          />
          <input
            type="color"
            value={color}
            onChange={(e) => {
              setColor(e.target.value);
              run(() => exec("foreColor", e.target.value));
            }}
            onMouseDown={(e) => e.stopPropagation()}
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
          />
        </label>
        <label
          title="Highlight color"
          className="relative flex h-7 w-7 cursor-pointer items-center justify-center rounded-md text-muted-foreground hover:bg-muted"
        >
          <Highlighter className="h-3.5 w-3.5" />
          <span
            className="absolute bottom-0.5 left-1 right-1 h-1 rounded-sm"
            style={{ background: highlight }}
          />
          <input
            type="color"
            value={highlight}
            onChange={(e) => {
              setHighlight(e.target.value);
              run(() => {
                // hiliteColor works in most browsers; fall back to backColor.
                if (!document.execCommand("hiliteColor", false, e.target.value)) {
                  exec("backColor", e.target.value);
                }
              });
            }}
            onMouseDown={(e) => e.stopPropagation()}
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
          />
        </label>
      </BtnGroup>

      <BtnGroup>
        <IconBtn
          title="Align left"
          active={isActive("justifyLeft")}
          onClick={() => run(() => exec("justifyLeft"))}
        >
          <AlignLeft className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn
          title="Align center"
          active={isActive("justifyCenter")}
          onClick={() => run(() => exec("justifyCenter"))}
        >
          <AlignCenter className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn
          title="Align right"
          active={isActive("justifyRight")}
          onClick={() => run(() => exec("justifyRight"))}
        >
          <AlignRight className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn
          title="Justify"
          active={isActive("justifyFull")}
          onClick={() => run(() => exec("justifyFull"))}
        >
          <AlignJustify className="h-3.5 w-3.5" />
        </IconBtn>
      </BtnGroup>

      <BtnGroup>
        <IconBtn
          title="Bullet list"
          active={isActive("insertUnorderedList")}
          onClick={() => run(() => exec("insertUnorderedList"))}
        >
          <List className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn
          title="Numbered list"
          active={isActive("insertOrderedList")}
          onClick={() => run(() => exec("insertOrderedList"))}
        >
          <ListOrdered className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn title="Decrease indent" onClick={() => run(() => exec("outdent"))}>
          <Outdent className="h-3.5 w-3.5" />
        </IconBtn>
        <IconBtn title="Increase indent" onClick={() => run(() => exec("indent"))}>
          <Indent className="h-3.5 w-3.5" />
        </IconBtn>
      </BtnGroup>

      <BtnGroup>
        <select
          title="Line spacing"
          onChange={(e) => {
            const v = e.target.value;
            if (!v) return;
            applyBlockStyle({ lineHeight: v });
            e.currentTarget.value = "";
          }}
          onMouseDown={(e) => e.stopPropagation()}
          defaultValue=""
          className="h-7 w-24 rounded-md border border-border bg-surface px-1 text-xs"
        >
          <option value="" disabled>
            Line spacing
          </option>
          {LINE_SPACINGS.map((l) => (
            <option key={l.value} value={l.value}>
              {l.label}
            </option>
          ))}
        </select>
        <select
          title="Paragraph spacing (space after)"
          onChange={(e) => {
            const v = e.target.value;
            if (!v) return;
            applyBlockStyle({ marginBottom: v });
            e.currentTarget.value = "";
          }}
          onMouseDown={(e) => e.stopPropagation()}
          defaultValue=""
          className="h-7 w-28 rounded-md border border-border bg-surface px-1 text-xs"
        >
          <option value="" disabled>
            Para spacing
          </option>
          {PARA_SPACINGS.map((l) => (
            <option key={l.value} value={l.value}>
              {l.label}px
            </option>
          ))}
        </select>
      </BtnGroup>

      <BtnGroup>
        <select
          title="Heading level"
          defaultValue=""
          onChange={(e) => {
            const v = e.target.value;
            if (!v) return;
            run(() => exec("formatBlock", v));
            e.currentTarget.value = "";
          }}
          onMouseDown={(e) => e.stopPropagation()}
          className="h-7 w-24 rounded-md border border-border bg-surface px-1 text-xs"
        >
          <option value="" disabled>Heading</option>
          {HEADING_BLOCKS.map((h) => (
            <option key={h.value} value={h.value}>{h.label}</option>
          ))}
        </select>
        <select
          title="Heading style"
          defaultValue={editorRef.current?.dataset.headingStyle ?? ""}
          onChange={(e) => {
            const v = e.target.value;
            const el = editorRef.current;
            if (!el) return;
            if (v) el.dataset.headingStyle = v;
            else delete el.dataset.headingStyle;
            onChange();
          }}
          onMouseDown={(e) => e.stopPropagation()}
          className="h-7 w-32 rounded-md border border-border bg-surface px-1 text-xs"
        >
          {HEADING_STYLES.map((h) => (
            <option key={h.value} value={h.value}>{h.label}</option>
          ))}
        </select>
        <select
          title="List style"
          defaultValue={editorRef.current?.dataset.listStyle ?? ""}
          onChange={(e) => {
            const v = e.target.value;
            const el = editorRef.current;
            if (!el) return;
            if (v) el.dataset.listStyle = v;
            else delete el.dataset.listStyle;
            onChange();
          }}
          onMouseDown={(e) => e.stopPropagation()}
          className="h-7 w-24 rounded-md border border-border bg-surface px-1 text-xs"
        >
          {LIST_STYLES.map((l) => (
            <option key={l.value} value={l.value}>{l.label}</option>
          ))}
        </select>
        <select
          title="Document theme"
          defaultValue={editorRef.current?.dataset.theme ?? ""}
          onChange={(e) => {
            const v = e.target.value;
            const el = editorRef.current;
            if (!el) return;
            if (v) el.dataset.theme = v;
            else delete el.dataset.theme;
            onChange();
          }}
          onMouseDown={(e) => e.stopPropagation()}
          className="h-7 w-32 rounded-md border border-border bg-surface px-1 text-xs"
        >
          {DOC_THEMES.map((t) => (
            <option key={t.value} value={t.value}>{t.label}</option>
          ))}
        </select>
      </BtnGroup>


      <div className="ml-auto flex items-center gap-1">
        <select
          title="Zoom"
          value={zoom}
          onChange={(e) => onZoomChange(Number(e.target.value))}
          onMouseDown={(e) => e.stopPropagation()}
          className="h-7 w-20 rounded-md border border-border bg-surface px-1 text-xs"
        >
          {ZOOM_LEVELS.map((z) => (
            <option key={z} value={z}>
              {Math.round(z * 100)}%
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
