import { useEffect, useRef, useState, type CSSProperties } from "react";
import type {
  BoxElement,
  DecorationBox,
  ImageBox,
  LetterheadTemplate,
  Region as RegionType,
  RegionBackground,
  TextBox,
} from "@/lib/letterhead/types";
import { FONT_FAMILIES, PAGE_DIMENSIONS, formatPageNumber } from "@/lib/letterhead/defaults";
import { buildDecorationSvg } from "@/lib/letterhead/defaults.helpers";
import { useLetterhead } from "@/lib/letterhead/context";
import { DraggableBox } from "./DraggableBox";

export function regionBackgroundStyle(bg: RegionBackground): CSSProperties {
  if (bg.kind === "none") return {};
  const opacity = Math.max(0, Math.min(1, bg.opacity ?? 1));
  const common: CSSProperties = { opacity };
  if (bg.kind === "solid") return { ...common, background: bg.color };
  if (bg.kind === "gradient")
    return { ...common, background: `linear-gradient(${bg.gradientAngle}deg, ${bg.color}, ${bg.gradientTo})` };
  if (bg.kind === "image" && bg.imageSrc)
    return {
      ...common,
      backgroundImage: `url(${bg.imageSrc})`,
      backgroundSize: "cover",
      backgroundPosition: "center",
      backgroundRepeat: "no-repeat",
    };
  if (bg.kind === "pattern") {
    const c = bg.color;
    let img = "";
    switch (bg.pattern) {
      case "dots":
        img = `radial-gradient(${c} 1px, transparent 1.5px)`;
        return { ...common, backgroundColor: bg.gradientTo, backgroundImage: img, backgroundSize: "10px 10px" };
      case "grid":
        img = `linear-gradient(${c} 1px, transparent 1px), linear-gradient(90deg, ${c} 1px, transparent 1px)`;
        return { ...common, backgroundColor: bg.gradientTo, backgroundImage: img, backgroundSize: "16px 16px" };
      case "stripes":
        return { ...common, backgroundImage: `repeating-linear-gradient(0deg, ${c} 0 2px, ${bg.gradientTo} 2px 10px)` };
      case "diag":
        return { ...common, backgroundImage: `repeating-linear-gradient(45deg, ${c} 0 2px, ${bg.gradientTo} 2px 10px)` };
    }
  }
  return {};
}

function BoxContent({
  box,
  editing,
  onCommit,
}: {
  box: BoxElement;
  editing: boolean;
  onCommit?: (html: string) => void;
}) {
  if (box.kind === "image") {
    return (
      <img
        src={(box as ImageBox).src}
        alt=""
        className="pointer-events-none h-full w-full object-contain"
        draggable={false}
      />
    );
  }
  if (box.kind === "decoration") {
    return (
      <div
        className="pointer-events-none h-full w-full"
        dangerouslySetInnerHTML={{ __html: buildDecorationSvg(box as DecorationBox) }}
      />
    );
  }
  const tb = box as TextBox;
  return (
    <div
      contentEditable={editing}
      suppressContentEditableWarning
      onBlur={(e) => onCommit?.(e.currentTarget.innerHTML)}
      onMouseDown={(e) => {
        if (editing) e.stopPropagation();
      }}
      className="h-full w-full overflow-hidden whitespace-pre-wrap break-words outline-none"
      style={{
        fontSize: `${tb.fontSize}pt`,
        fontFamily: FONT_FAMILIES[tb.fontFamily],
        color: tb.color,
        fontWeight: tb.bold ? 700 : 400,
        fontStyle: tb.italic ? "italic" : "normal",
        textAlign: tb.align,
        pointerEvents: editing ? "auto" : "none",
        cursor: editing ? "text" : "inherit",
        userSelect: editing ? "text" : "none",
      }}
      dangerouslySetInnerHTML={{ __html: tb.html }}
    />
  );
}

function Region({
  template,
  region,
  locked,
  contentWidthMm,
  heightMm,
}: {
  template: LetterheadTemplate;
  region: RegionType;
  locked: boolean;
  contentWidthMm: number;
  heightMm: number;
}) {
  const { selection, multiSelection, select, selectMany, updateBox, removeBox, isItemSelected } =
    useLetterhead();
  const ref = useRef<HTMLDivElement>(null);
  const boxes = region === "header" ? template.header : template.footer;
  const selKind = region === "header" ? "headerBox" : "footerBox";
  const [editingId, setEditingId] = useState<string | null>(null);
  const suppressNextClickRef = useRef(false);
  const [marquee, setMarquee] = useState<null | {
    startX: number;
    startY: number;
    curX: number;
    curY: number;
    additive: boolean;
    baseline: import("@/lib/letterhead/types").SelectionItem[];
  }>(null);
  const marqueeRef = useRef<typeof marquee>(null);
  marqueeRef.current = marquee;



  useEffect(() => {
    if (!editingId) return;
    const stillSelected =
      selection?.kind === selKind && selection.id === editingId;
    if (!stillSelected) setEditingId(null);
  }, [selection, selKind, editingId]);

  useEffect(() => {
    if (locked && editingId) setEditingId(null);
  }, [locked, editingId]);

  // Marquee mousemove / mouseup listeners
  useEffect(() => {
    if (!marquee) return;
    const onMove = (e: MouseEvent) => {
      const el = ref.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      setMarquee((m) =>
        m
          ? {
              ...m,
              curX: Math.max(0, Math.min(r.width, e.clientX - r.left)),
              curY: Math.max(0, Math.min(r.height, e.clientY - r.top)),
            }
          : m,
      );
    };
    const onUp = () => {
      const el = ref.current;
      const m = marqueeRef.current;
      if (!el || !m) {
        setMarquee(null);
        return;
      }
      const r = el.getBoundingClientRect();
      const mmPerPxX = contentWidthMm / r.width;
      const mmPerPxY = heightMm / r.height;
      const x1 = Math.min(m.startX, m.curX) * mmPerPxX;
      const y1 = Math.min(m.startY, m.curY) * mmPerPxY;
      const x2 = Math.max(m.startX, m.curX) * mmPerPxX;
      const y2 = Math.max(m.startY, m.curY) * mmPerPxY;
      const dragged = Math.abs(m.curX - m.startX) > 2 ||
        Math.abs(m.curY - m.startY) > 2;
      if (!dragged) {
        setMarquee(null);
        return; // let click bubble to canvas (which clears selection)
      }
      suppressNextClickRef.current = true;
      // Hits from rectangle; expand to include full group of any hit box.
      const hitBoxes = boxes
        .filter((b) => !b.hidden)
        .filter((b) => b.x < x2 && b.x + b.width > x1 && b.y < y2 && b.y + b.height > y1);
      const hitGroupIds = new Set(
        hitBoxes.map((b) => b.groupId).filter((g): g is string => !!g),
      );
      const hits = boxes
        .filter((b) => !b.hidden)
        .filter(
          (b) => hitBoxes.some((h) => h.id === b.id) || (b.groupId && hitGroupIds.has(b.groupId)),
        )
        .map((b) => ({ kind: selKind as "headerBox" | "footerBox", id: b.id }));
      if (m.additive) {
        const existing = new Set(m.baseline.map((i) => `${i.kind}:${i.id}`));
        const merged = [...m.baseline];
        for (const h of hits) {
          const k = `${h.kind}:${h.id}`;
          if (!existing.has(k)) {
            existing.add(k);
            merged.push(h);
          }
        }
        selectMany(merged);
      } else {
        selectMany(hits);

      }
      setMarquee(null);
    };

    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [marquee, boxes, contentWidthMm, heightMm, selKind, select, selectMany]);

  const onRegionMouseDown = (e: React.MouseEvent) => {
    if (locked) return;
    if (e.target !== e.currentTarget) return; // clicked on a box
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    setMarquee({
      startX: e.clientX - r.left,
      startY: e.clientY - r.top,
      curX: e.clientX - r.left,
      curY: e.clientY - r.top,
      additive: e.shiftKey || e.ctrlKey || e.metaKey,
      baseline: e.shiftKey || e.ctrlKey || e.metaKey ? multiSelection : [],
    });
  };

  return (
    <div
      ref={ref}
      className="relative"
      onMouseDown={onRegionMouseDown}
      onClickCapture={(e) => {
        if (suppressNextClickRef.current) {
          suppressNextClickRef.current = false;
          e.stopPropagation();
        }
      }}

      style={{
        width: `${contentWidthMm}mm`,
        height: `${heightMm}mm`,
        outline: locked
          ? "none"
          : "1px dashed color-mix(in oklab, var(--primary) 25%, transparent)",
      }}
    >
      {boxes.map((b) => {
        if (b.hidden) return null;
        const isSelected = isItemSelected({ kind: selKind, id: b.id });
        const isEditing = !locked && b.kind === "text" && editingId === b.id;
        return (
          <DraggableBox
            key={b.id}
            box={b}
            selKind={selKind}
            containerRef={ref}
            regionWidthMm={contentWidthMm}
            regionHeightMm={heightMm}
            disabled={locked}
            isSelected={isSelected}
            editing={isEditing}
            onSelect={() => select({ kind: selKind, id: b.id })}
            onBeginEdit={() => {
              if (b.kind !== "text") return;
              select({ kind: selKind, id: b.id });
              setEditingId(b.id);
            }}
            onUpdate={(patch) => updateBox(region, b.id, patch)}
            onRemove={() => removeBox(region, b.id)}
          >
            <BoxContent
              box={b}
              editing={isEditing}
              onCommit={(html) => updateBox(region, b.id, { html } as Partial<TextBox> & Partial<ImageBox>)}
            />
          </DraggableBox>
        );
      })}
      {marquee && (
        <div
          className="pointer-events-none absolute border border-primary bg-primary/10"
          style={{
            left: Math.min(marquee.startX, marquee.curX),
            top: Math.min(marquee.startY, marquee.curY),
            width: Math.abs(marquee.curX - marquee.startX),
            height: Math.abs(marquee.curY - marquee.startY),
          }}
        />
      )}
    </div>
  );
}


type PageProps = {
  template: LetterheadTemplate;
  pageNumber?: number;
  totalPages?: number;
  headerLocked: boolean;
  footerLocked: boolean;
  children?: React.ReactNode;
};

export function LetterheadPage({
  template,
  pageNumber = 1,
  totalPages = 1,
  headerLocked,
  footerLocked,
  children,
}: PageProps) {
  const { pageSetup, pageNumber: pn, signature } = template;
  const dims = PAGE_DIMENSIONS[pageSetup.size];
  const portrait = pageSetup.orientation === "portrait";
  const pageW = portrait ? dims.w : dims.h;
  const pageH = portrait ? dims.h : dims.w;
  const contentW = pageW - pageSetup.margins.left - pageSetup.margins.right;

  const bodyStyle: CSSProperties = {
    paddingLeft: `${pageSetup.margins.left}mm`,
    paddingRight: `${pageSetup.margins.right}mm`,
  };

  const showPn =
    pn.enabled &&
    (pn.scope === "all" ||
      (pn.scope === "firstOnly" && pageNumber === 1) ||
      (pn.scope === "exceptFirst" && pageNumber > 1));


  return (
    <div
      className="relative bg-white flex flex-col"
      style={{
        width: `${pageW}mm`,
        minHeight: `${pageH}mm`,
        boxShadow: "var(--shadow-page)",
        border: "1px solid var(--border)",
      }}
    >
      {/* Header */}
      <div
        className="relative"
        style={{ paddingTop: `${pageSetup.margins.top}mm` }}
      >
        <div
          className="pointer-events-none absolute inset-0"
          style={regionBackgroundStyle(template.headerBackground)}
        />
        <div
          className="relative"
          style={{ paddingLeft: `${pageSetup.margins.left}mm`, paddingRight: `${pageSetup.margins.right}mm` }}
        >
          <Region
            template={template}
            region="header"
            locked={headerLocked}
            contentWidthMm={contentW}
            heightMm={pageSetup.headerHeight}
          />
        </div>
      </div>

      {/* Body (flex-1 pushes footer to bottom) */}
      <div style={bodyStyle} className="flex-1 min-h-[100mm] py-4 bg-white">
        {children}
      </div>

      {/* Signature */}
      {signature.enabled && (
        <div
          style={{
            paddingLeft: `${pageSetup.margins.left}mm`,
            paddingRight: `${pageSetup.margins.right}mm`,
          }}
          className="flex justify-end pb-4"
        >
          <div
            style={{ width: `${signature.width}mm`, height: `${signature.height}mm` }}
            className="flex flex-col items-center justify-end text-xs"
          >
            {signature.mode === "image" && signature.imageSrc ? (
              <img
                src={signature.imageSrc}
                alt="Signature"
                className="max-h-full max-w-full object-contain"
              />
            ) : (
              <div className="h-full w-full border-b border-foreground/60" />
            )}
            <div className="mt-1 text-muted-foreground">{signature.label}</div>
          </div>
        </div>
      )}

      {/* Page number strip (above footer when footer-located) */}
      {showPn && pn.location === "footer" && (
        <div
          className="text-xs text-muted-foreground flex"
          style={{
            paddingLeft: `${pageSetup.margins.left}mm`,
            paddingRight: `${pageSetup.margins.right}mm`,
            justifyContent:
              pn.position === "left" ? "flex-start" : pn.position === "right" ? "flex-end" : "center",
          }}
        >
          {formatPageNumber(pn.format, pageNumber, totalPages)}
        </div>
      )}

      {/* Footer — anchored to bottom via flex layout */}
      <div
        className="relative mt-auto"
        style={{ paddingBottom: `${pageSetup.margins.bottom}mm` }}
      >
        <div
          className="pointer-events-none absolute inset-0"
          style={regionBackgroundStyle(template.footerBackground)}
        />
        <div
          className="relative"
          style={{ paddingLeft: `${pageSetup.margins.left}mm`, paddingRight: `${pageSetup.margins.right}mm` }}
        >
          <Region
            template={template}
            region="footer"
            locked={footerLocked}
            contentWidthMm={contentW}
            heightMm={pageSetup.footerHeight}
          />
        </div>
      </div>

      {/* Header-located page number overlay */}
      {showPn && pn.location === "header" && (
        <div
          className="pointer-events-none absolute inset-x-0 flex text-xs text-muted-foreground"
          style={{
            top: "4mm",
            paddingLeft: `${pageSetup.margins.left}mm`,
            paddingRight: `${pageSetup.margins.right}mm`,
            justifyContent:
              pn.position === "left" ? "flex-start" : pn.position === "right" ? "flex-end" : "center",
          }}
        >
          {formatPageNumber(pn.format, pageNumber, totalPages)}
        </div>
      )}
    </div>
  );
}

