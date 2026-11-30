import { useMemo, useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Copy,
  Eye,
  EyeOff,
  Minus,
  Plus,
  Trash2,
  Image as ImageIcon,
  Type,
} from "lucide-react";
import { useLetterhead } from "@/lib/letterhead/context";
import { PAGE_DIMENSIONS } from "@/lib/letterhead/defaults";
import { blocksFor, positionBlockBelow } from "@/lib/letterhead/blocks";
import type { BoxElement, DecorationBox, ImageBox, Region, TextBox } from "@/lib/letterhead/types";

function blockLabel(b: BoxElement, idx: number): string {
  if (b.kind === "image") return `Image ${idx + 1}`;
  if (b.kind === "decoration") return `Decoration · ${(b as DecorationBox).style}`;
  const text = (b as TextBox).html.replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").trim();
  return text ? (text.length > 32 ? text.slice(0, 32) + "…" : text) : `Text ${idx + 1}`;
}

export function BlocksPanel({ region }: { region: Region }) {
  const {
    template,
    selection,
    select,
    addBoxes,
    removeBox,
    reorderBox,
    updateBox,
    duplicateBox,
    toggleBoxHidden,
    headerLocked,
    footerLocked,
  } = useLetterhead();

  const locked = region === "header" ? headerLocked : footerLocked;
  const list = region === "header" ? template.header : template.footer;
  const selKind = region === "header" ? "headerBox" : "footerBox";
  const sectionWord = region === "header" ? "Block" : "Section";

  const [openMap, setOpenMap] = useState<Record<string, boolean>>({});
  const [pickerOpen, setPickerOpen] = useState(false);
  const blocks = useMemo(() => blocksFor(region), [region]);

  const contentW =
    PAGE_DIMENSIONS[template.pageSetup.size].w -
    template.pageSetup.margins.left -
    template.pageSetup.margins.right;
  const regionH =
    region === "header" ? template.pageSetup.headerHeight : template.pageSetup.footerHeight;

  const insertBlock = (id: string) => {
    const def = blocks.find((b) => b.id === id);
    if (!def) return;
    const built = positionBlockBelow(def.build(), list, contentW, regionH);
    addBoxes(region, built);
    setPickerOpen(false);
  };

  return (
    <div className="space-y-2">
      <div className="relative">
        <button
          disabled={locked}
          onClick={() => setPickerOpen((o) => !o)}
          className="flex w-full items-center justify-center gap-1 rounded-md border border-primary bg-accent px-2 py-1.5 text-xs font-medium text-primary hover:bg-accent/70 disabled:opacity-40"
        >
          <Plus className="h-3 w-3" /> Add {region === "header" ? "Header" : "Footer"} {sectionWord}
        </button>
        {pickerOpen && !locked && (
          <div className="absolute z-20 mt-1 w-full rounded-md border border-border bg-surface shadow-lg">
            {blocks.map((b) => (
              <button
                key={b.id}
                onClick={() => insertBlock(b.id)}
                className="block w-full px-3 py-1.5 text-left text-xs hover:bg-muted"
              >
                {b.name}
              </button>
            ))}
          </div>
        )}
      </div>

      {list.length === 0 && (
        <div className="rounded-md border border-dashed border-border p-3 text-center text-[11px] text-muted-foreground">
          No blocks yet. Add one above.
        </div>
      )}

      <ul className="space-y-1">
        {list.map((b, idx) => {
          const isSel = selection?.kind === selKind && selection.id === b.id;
          const open = !!openMap[b.id];
          return (
            <li
              key={b.id}
              className={`rounded-md border ${isSel ? "border-primary bg-accent" : "border-border"}`}
            >
              <div className="flex items-center gap-1 px-1.5 py-1">
                <button
                  onClick={() => setOpenMap((m) => ({ ...m, [b.id]: !open }))}
                  className="rounded p-1 text-muted-foreground hover:bg-muted"
                  title={open ? "Collapse" : "Expand"}
                >
                  {open ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                </button>
                {b.kind === "image" ? (
                  <ImageIcon className="h-3 w-3 text-muted-foreground" />
                ) : b.kind === "decoration" ? (
                  <Minus className="h-3 w-3 text-muted-foreground" />
                ) : (
                  <Type className="h-3 w-3 text-muted-foreground" />
                )}
                <button
                  onClick={() => select({ kind: selKind, id: b.id })}
                  className="flex-1 truncate text-left text-[11px]"
                  title="Select on canvas"
                >
                  {blockLabel(b, idx)}
                </button>
                <button
                  disabled={locked || idx === 0}
                  onClick={() => reorderBox(region, b.id, "up")}
                  className="rounded p-1 text-muted-foreground hover:bg-muted disabled:opacity-30"
                  title="Move up"
                >
                  <ChevronUp className="h-3 w-3" />
                </button>
                <button
                  disabled={locked || idx === list.length - 1}
                  onClick={() => reorderBox(region, b.id, "down")}
                  className="rounded p-1 text-muted-foreground hover:bg-muted disabled:opacity-30"
                  title="Move down"
                >
                  <ChevronDown className="h-3 w-3" />
                </button>
                <button
                  disabled={locked}
                  onClick={() => toggleBoxHidden(region, b.id)}
                  className="rounded p-1 text-muted-foreground hover:bg-muted disabled:opacity-30"
                  title={b.hidden ? "Show" : "Hide"}
                >
                  {b.hidden ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                </button>
                <button
                  disabled={locked}
                  onClick={() => duplicateBox(region, b.id)}
                  className="rounded p-1 text-muted-foreground hover:bg-muted disabled:opacity-30"
                  title="Duplicate"
                >
                  <Copy className="h-3 w-3" />
                </button>
                <button
                  disabled={locked}
                  onClick={() => removeBox(region, b.id)}
                  className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-destructive disabled:opacity-30"
                  title="Delete"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
              {open && (
                <div className="border-t px-2 py-2 text-[11px]">
                  {b.kind === "text" ? (
                    <textarea
                      className="w-full rounded border border-border bg-surface px-2 py-1 text-[11px] outline-none focus:border-primary"
                      rows={2}
                      disabled={locked}
                      value={(b as TextBox).html.replace(/<br\/?>/g, "\n")}
                      onChange={(e) =>
                        updateBox(region, b.id, {
                          html: e.target.value.replace(/\n/g, "<br/>"),
                        } as Partial<TextBox> & Partial<ImageBox>)
                      }
                    />
                  ) : b.kind === "image" ? (
                    <div className="flex items-center gap-2">
                      <img
                        src={(b as ImageBox).src}
                        alt=""
                        className="h-8 w-8 rounded border border-border object-contain"
                      />
                      <span className="text-muted-foreground">
                        {Math.round(b.width)}×{Math.round(b.height)} mm
                      </span>
                    </div>
                  ) : (
                    <div className="text-muted-foreground">
                      {(b as DecorationBox).style} · {Math.round(b.width)}×{Math.round(b.height)} mm
                    </div>
                  )}
                  <div className="mt-1 text-[10px] text-muted-foreground">
                    Drag on the page to move · drag the corner to resize.
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
