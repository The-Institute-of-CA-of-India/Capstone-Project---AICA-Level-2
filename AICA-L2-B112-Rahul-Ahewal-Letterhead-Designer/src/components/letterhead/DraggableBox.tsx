import { useEffect, useRef, useState, type ReactNode } from "react";
import { Trash2 } from "lucide-react";
import type { BoxElement, DecorationBox, ImageBox, SelectionItem, TextBox } from "@/lib/letterhead/types";
import { useLetterhead } from "@/lib/letterhead/context";

type Patch = Partial<TextBox> & Partial<ImageBox> & Partial<DecorationBox>;

type Props = {
  box: BoxElement;
  selKind: SelectionItem["kind"];
  containerRef: React.RefObject<HTMLDivElement | null>;
  regionWidthMm: number;
  regionHeightMm: number;
  disabled?: boolean;
  isSelected: boolean;
  editing?: boolean;
  onSelect: () => void;
  onBeginEdit?: () => void;
  onUpdate: (patch: Patch) => void;
  onRemove: () => void;
  children: ReactNode;
};


export function DraggableBox({
  box,
  selKind,
  containerRef,
  regionWidthMm,
  regionHeightMm,
  disabled,
  isSelected,
  editing = false,
  onSelect,
  onBeginEdit,
  onUpdate,
  onRemove,
  children,
}: Props) {
  const {
    beginBatch,
    endBatch,
    multiSelection,
    isItemSelected,
    toggleSelect,
    moveSelectedBy,
  } = useLetterhead();
  const [drag, setDrag] = useState<null | {
    mode: "move" | "resize" | "group-move";
    startX: number;
    startY: number;
    orig: { x: number; y: number; width: number; height: number };
    aspect: number;
    isImage: boolean;
    lastDx: number;
    lastDy: number;
  }>(null);
  const prevUserSelect = useRef<string>("");

  useEffect(() => {
    if (!drag) return;
    const mmPerPxX = regionWidthMm / (containerRef.current?.clientWidth ?? 1);
    const mmPerPxY = regionHeightMm / (containerRef.current?.clientHeight ?? 1);

    prevUserSelect.current = document.body.style.userSelect;
    document.body.style.userSelect = "none";
    document.body.style.cursor = drag.mode === "resize" ? "se-resize" : "grabbing";

    const onMove = (e: MouseEvent) => {
      e.preventDefault();
      const dxMm = (e.clientX - drag.startX) * mmPerPxX;
      const dyMm = (e.clientY - drag.startY) * mmPerPxY;
      if (drag.mode === "move") {
        onUpdate({
          x: Math.max(0, Math.min(regionWidthMm - drag.orig.width, drag.orig.x + dxMm)),
          y: Math.max(0, Math.min(regionHeightMm - drag.orig.height, drag.orig.y + dyMm)),
        });
      } else if (drag.mode === "group-move") {
        // Apply incremental delta since last frame — moveSelectedBy translates
        // every selected box (across regions) and clamps per its region.
        const incDx = dxMm - drag.lastDx;
        const incDy = dyMm - drag.lastDy;
        if (incDx !== 0 || incDy !== 0) {
          moveSelectedBy(incDx, incDy);
          drag.lastDx = dxMm;
          drag.lastDy = dyMm;
        }
      } else {
        let newW = Math.max(10, drag.orig.width + dxMm);
        let newH = Math.max(6, drag.orig.height + dyMm);
        if (e.shiftKey && drag.isImage && drag.aspect > 0) {
          if (Math.abs(dxMm) >= Math.abs(dyMm)) newH = newW / drag.aspect;
          else newW = newH * drag.aspect;
        }
        newW = Math.min(regionWidthMm - drag.orig.x, newW);
        newH = Math.min(regionHeightMm - drag.orig.y, newH);
        onUpdate({ width: newW, height: newH });
      }
    };
    const onUp = () => {
      setDrag(null);
      document.body.style.userSelect = prevUserSelect.current;
      document.body.style.cursor = "";
      endBatch();
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [drag, onUpdate, moveSelectedBy, regionWidthMm, regionHeightMm, containerRef, endBatch]);

  const startDrag = (e: React.MouseEvent, mode: "move" | "resize") => {
    if (disabled) return;
    if (editing && mode === "move") return;
    const isModifier = e.shiftKey || e.ctrlKey || e.metaKey;
    // Shift/Ctrl/Cmd + click → toggle in multi-selection, no drag.
    if (mode === "move" && isModifier) {
      e.stopPropagation();
      e.preventDefault();
      toggleSelect({ kind: selKind, id: box.id });
      return;
    }
    e.stopPropagation();
    e.preventDefault();
    const alreadyInMulti =
      isItemSelected({ kind: selKind, id: box.id }) && multiSelection.length > 1;
    if (!alreadyInMulti) onSelect();
    beginBatch();
    setDrag({
      mode: mode === "move" && alreadyInMulti ? "group-move" : mode,
      startX: e.clientX,
      startY: e.clientY,
      orig: { x: box.x, y: box.y, width: box.width, height: box.height },
      aspect: box.width > 0 && box.height > 0 ? box.width / box.height : 1,
      isImage: box.kind === "image",
      lastDx: 0,
      lastDy: 0,
    });
  };


  return (
    <div
      onMouseDown={(e) => startDrag(e, "move")}
      onClick={(e) => {
        e.stopPropagation();
        if (disabled) return;
        if (e.shiftKey || e.ctrlKey || e.metaKey) return; // handled on mousedown
        onSelect();
      }}

      onDoubleClick={(e) => {
        if (disabled) return;
        e.stopPropagation();
        onBeginEdit?.();
      }}
      className="group absolute select-none"
      style={{
        left: `${box.x}mm`,
        top: `${box.y}mm`,
        width: `${box.width}mm`,
        height: `${box.height}mm`,
        cursor: disabled
          ? "default"
          : editing
            ? "text"
            : drag?.mode === "move"
              ? "grabbing"
              : "grab",
        outline: disabled ? "none" : isSelected ? "1.5px solid var(--primary)" : "none",
        userSelect: drag ? "none" : undefined,
      }}
    >
      <div className="h-full w-full" style={{ pointerEvents: disabled || editing ? "auto" : "none" }}>
        {children}
      </div>

      {!disabled && isSelected && (
        <>
          <button
            onMouseDown={(e) => e.stopPropagation()}
            onClick={(e) => {
              e.stopPropagation();
              onRemove();
            }}
            className="absolute -right-3 -top-3 z-10 flex h-6 w-6 items-center justify-center rounded-full bg-destructive text-destructive-foreground shadow"
            aria-label="Delete"
          >
            <Trash2 className="h-3 w-3" />
          </button>
          <div
            onMouseDown={(e) => startDrag(e, "resize")}
            className="absolute -bottom-1 -right-1 z-10 h-3 w-3 cursor-se-resize border border-white bg-primary"
            title="Drag to resize (Shift = keep aspect on images)"
          />
        </>
      )}

      {!disabled && !isSelected && (
        <div
          className="pointer-events-none absolute inset-0"
          style={{ outline: "1px dashed color-mix(in oklab, var(--primary) 40%, transparent)" }}
        />
      )}
    </div>
  );
}
