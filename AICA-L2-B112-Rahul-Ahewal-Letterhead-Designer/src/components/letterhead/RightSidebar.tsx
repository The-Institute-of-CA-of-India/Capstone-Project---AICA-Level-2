import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ChevronDown,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Type,
  Image as ImageIcon,
  Trash2,
  Bold,
  Italic,
  AlignLeft,
  AlignCenter,
  AlignRight,
  Lock,
  Unlock,
  LayoutTemplate,
  PanelTop,
  PanelBottom,
  Settings2,
  Hash,
  PenLine,
  Palette,
  Boxes,
} from "lucide-react";
import {
  loadRightSidebarCollapsed,
  saveRightSidebarCollapsed,
  loadSectionOpen,
  saveSectionOpen,
} from "@/lib/letterhead/storage";

import { useLetterhead } from "@/lib/letterhead/context";
import {
  FONT_FAMILY_LABELS,
  makeImageBox,
  makeTextBox,
} from "@/lib/letterhead/defaults";
import { HEADER_PRESETS, FOOTER_PRESETS, type Preset } from "@/lib/letterhead/presets";
import {
  CUSTOMIZE_CATEGORIES,
  CUSTOMIZE_ITEMS,
  INSERT_BODY_HTML_EVENT,
  wrapBodyEmbed,
  type CustomizeCategory,
  type CustomizeTarget,
} from "@/lib/letterhead/customize";
import { PAGE_DIMENSIONS } from "@/lib/letterhead/defaults";
import { BlocksPanel } from "./BlocksPanel";
import type {
  BoxElement,
  DecorationBox,
  DecorationStyle,
  FontFamilyKey,
  ImageBox,
  Orientation,
  PageNumberFormat,
  PageNumberLocation,
  PageNumberPosition,
  PageNumberScope,
  PageSize,
  Region,
  RegionBackground,
  TextBox,
} from "@/lib/letterhead/types";

// ---------------- Building blocks ----------------

function Section({
  title,
  defaultOpen,
  storageKey,
  right,
  children,
}: {
  title: string;
  defaultOpen?: boolean;
  storageKey?: string;
  right?: ReactNode;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(() =>
    storageKey ? loadSectionOpen(storageKey, !!defaultOpen) : !!defaultOpen,
  );
  const toggle = () => {
    setOpen((o) => {
      const next = !o;
      if (storageKey) saveSectionOpen(storageKey, next);
      return next;
    });
  };
  return (
    <div className="border-b">
      <button
        onClick={toggle}
        className="flex w-full items-center justify-between px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-muted-foreground hover:bg-muted"
      >
        <span className="flex items-center gap-2">
          {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
          {title}
        </span>
        {right}
      </button>
      {open && <div className="space-y-3 px-4 pb-4 text-xs">{children}</div>}
    </div>
  );
}


function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
        {label}
      </span>
      {children}
    </label>
  );
}

const inputCls =
  "w-full rounded-md border border-border bg-surface px-2 py-1.5 text-xs outline-none focus:border-primary focus:ring-1 focus:ring-primary";

// ---------------- Preset gallery ----------------

function PresetThumbnail({ preset }: { preset: Preset }) {
  // A tiny 170×35 (or 170×25) proxy — scale to 160×32.
  const REGION_W = 170;
  const REGION_H = 35;
  const boxes = preset.build();
  return (
    <div
      className="relative w-full overflow-hidden rounded border border-border bg-white"
      style={{ aspectRatio: `${REGION_W} / ${REGION_H}` }}
    >
      {boxes.map((b) => {
        const style = {
          position: "absolute" as const,
          left: `${(b.x / REGION_W) * 100}%`,
          top: `${(b.y / REGION_H) * 100}%`,
          width: `${(b.width / REGION_W) * 100}%`,
          height: `${(b.height / REGION_H) * 100}%`,
        };
        if (b.kind === "image") {
          return <div key={b.id} style={style} className="bg-muted" />;
        }
        if (b.kind === "decoration") {
          return <div key={b.id} style={{ ...style, background: b.color, opacity: b.opacity }} />;
        }
        return (
          <div
            key={b.id}
            style={{
              ...style,
              fontSize: `${Math.max(4, b.fontSize * 0.3)}px`,
              color: b.color,
              fontWeight: b.bold ? 700 : 400,
              fontStyle: b.italic ? "italic" : "normal",
              textAlign: b.align,
              overflow: "hidden",
              lineHeight: 1.1,
            }}
            dangerouslySetInnerHTML={{ __html: b.html }}
          />
        );
      })}
    </div>
  );
}

function PresetGallery({
  presets,
  activeId,
  onSelect,
}: {
  presets: Preset[];
  activeId?: string;
  onSelect: (id: string) => void;
}) {
  return (
    <div className="grid grid-cols-2 gap-2">
      {presets.map((p) => {
        const active = activeId === p.id;
        return (
          <button
            key={p.id}
            onClick={() => onSelect(p.id)}
            className={`group flex flex-col gap-1 rounded-md border p-1.5 text-left transition-colors ${
              active
                ? "border-primary bg-accent"
                : "border-border hover:border-primary/50 hover:bg-muted"
            }`}
            title={p.description}
          >
            <PresetThumbnail preset={p} />
            <span className="truncate text-[10px] font-medium">{p.name}</span>
          </button>
        );
      })}
    </div>
  );
}

// ---------------- Region toolbox (add / lock) ----------------

function RegionToolbox({ region }: { region: Region }) {
  const {
    addBox,
    headerLocked,
    footerLocked,
    setHeaderLocked,
    setFooterLocked,
  } = useLetterhead();
  const fileRef = useRef<HTMLInputElement>(null);
  const logoRef = useRef<HTMLInputElement>(null);
  const locked = region === "header" ? headerLocked : footerLocked;
  const setLocked = region === "header" ? setHeaderLocked : setFooterLocked;

  const onFile = (f: File | null, opts?: Partial<ImageBox>) => {
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => addBox(region, makeImageBox(String(reader.result), opts));
    reader.readAsDataURL(f);
  };

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <button
        disabled={locked}
        onClick={() => addBox(region, makeTextBox({ html: "New text" }))}
        className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 hover:bg-muted disabled:opacity-40"
      >
        <Type className="h-3 w-3" /> Text
      </button>
      <button
        disabled={locked}
        onClick={() => fileRef.current?.click()}
        className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 hover:bg-muted disabled:opacity-40"
      >
        <ImageIcon className="h-3 w-3" /> Image
      </button>
      <button
        disabled={locked}
        onClick={() => logoRef.current?.click()}
        className="inline-flex items-center gap-1 rounded-md border border-primary px-2 py-1 text-primary hover:bg-accent disabled:opacity-40"
      >
        <ImageIcon className="h-3 w-3" /> Logo
      </button>
      <button
        onClick={() => setLocked(!locked)}
        className={`ml-auto inline-flex items-center gap-1 rounded-md border px-2 py-1 ${
          locked ? "border-border bg-muted" : "border-primary/40 bg-accent"
        }`}
      >
        {locked ? (
          <>
            <Lock className="h-3 w-3" /> Locked
          </>
        ) : (
          <>
            <Unlock className="h-3 w-3 text-primary" /> Unlocked
          </>
        )}
      </button>
      <input
        ref={fileRef}
        type="file"
        accept="image/png,image/jpeg,image/svg+xml"
        className="hidden"
        onChange={(e) => onFile(e.target.files?.[0] ?? null)}
      />
      <input
        ref={logoRef}
        type="file"
        accept="image/png,image/jpeg,image/svg+xml"
        className="hidden"
        onChange={(e) => onFile(e.target.files?.[0] ?? null, { width: 40, height: 25, x: 5, y: 3 })}
      />
    </div>
  );
}

// ---------------- Selected box formatting panel ----------------

function SelectedFormattingSection() {
  const { selection, template, updateBox, removeBox } = useLetterhead();
  if (!selection) return null;
  const region: Region = selection.kind === "headerBox" ? "header" : "footer";
  const list = region === "header" ? template.header : template.footer;
  const box = list.find((b) => b.id === selection.id);
  if (!box) return null;

  type AnyBoxPatch = Partial<TextBox> & Partial<ImageBox> & Partial<DecorationBox>;
  const setPatch = (patch: AnyBoxPatch) => updateBox(region, box.id, patch);

  const kindLabel =
    box.kind === "text" ? "Text" : box.kind === "image" ? "Image" : "Decoration";

  return (
    <Section title={`Format · ${kindLabel} (${region})`} defaultOpen>
      {box.kind === "text" ? (
        <TextFormatting box={box} onPatch={(p) => setPatch(p as AnyBoxPatch)} />
      ) : box.kind === "image" ? (
        <ImageFormatting box={box} onPatch={(p) => setPatch(p as AnyBoxPatch)} />
      ) : (
        <DecorationFormatting box={box} onPatch={(p) => setPatch(p as AnyBoxPatch)} />
      )}

      <div className="grid grid-cols-2 gap-2 pt-1">
        <Field label="Width (mm)">
          <input
            type="number"
            className={inputCls}
            value={Math.round(box.width)}
            onChange={(e) => setPatch({ width: Number(e.target.value) || 10 })}
          />
        </Field>
        <Field label="Height (mm)">
          <input
            type="number"
            className={inputCls}
            value={Math.round(box.height)}
            onChange={(e) => setPatch({ height: Number(e.target.value) || 6 })}
          />
        </Field>
        <Field label="X (mm)">
          <input
            type="number"
            className={inputCls}
            value={Math.round(box.x)}
            onChange={(e) => setPatch({ x: Number(e.target.value) || 0 })}
          />
        </Field>
        <Field label="Y (mm)">
          <input
            type="number"
            className={inputCls}
            value={Math.round(box.y)}
            onChange={(e) => setPatch({ y: Number(e.target.value) || 0 })}
          />
        </Field>
      </div>

      <button
        onClick={() => removeBox(region, box.id)}
        className="mt-2 flex w-full items-center justify-center gap-1 rounded-md border border-destructive px-2 py-1.5 text-xs text-destructive hover:bg-destructive/10"
      >
        <Trash2 className="h-3 w-3" /> Remove
      </button>
    </Section>
  );
}

function SelectedFormattingBranch() {
  const { multiSelection } = useLetterhead();
  if (multiSelection.length > 1) return <GroupFormattingSection />;
  return <SelectedFormattingSection />;
}

function GroupFormattingSection() {
  const {
    multiSelection,
    template,
    patchSelected,
    duplicateSelected,
    deleteSelected,
    alignSelected,
    distributeSelected,
  } = useLetterhead();

  const selectedBoxes: BoxElement[] = multiSelection
    .map((it) => {
      const list = it.kind === "headerBox" ? template.header : template.footer;
      return list.find((b) => b.id === it.id);
    })
    .filter((b): b is BoxElement => !!b);

  if (selectedBoxes.length === 0) return null;

  const allText = selectedBoxes.every((b) => b.kind === "text");
  const kinds = new Set(selectedBoxes.map((b) => b.kind));
  const kindLabel =
    kinds.size === 1
      ? [...kinds][0] === "text"
        ? "Text"
        : [...kinds][0] === "image"
          ? "Image"
          : "Decoration"
      : "Mixed";

  // For text-only groups, determine "common" values or fall back to first.
  const first = selectedBoxes[0] as TextBox;

  return (
    <Section title={`Group · ${selectedBoxes.length} ${kindLabel} objects`} defaultOpen>
      {allText && (
        <>
          <div className="text-[11px] text-muted-foreground">
            Changes apply to every selected text box.
          </div>
          <div className="flex gap-1">
            <button
              onClick={() => patchSelected({ bold: !first.bold })}
              className="flex-1 rounded border border-border px-2 py-1"
              title="Toggle bold"
            >
              <Bold className="mx-auto h-3 w-3" />
            </button>
            <button
              onClick={() => patchSelected({ italic: !first.italic })}
              className="flex-1 rounded border border-border px-2 py-1"
              title="Toggle italic"
            >
              <Italic className="mx-auto h-3 w-3" />
            </button>
          </div>
          <div className="flex gap-1">
            {(["left", "center", "right"] as const).map((a) => {
              const Icon = a === "left" ? AlignLeft : a === "center" ? AlignCenter : AlignRight;
              return (
                <button
                  key={a}
                  onClick={() => patchSelected({ align: a })}
                  className="flex-1 rounded border border-border px-2 py-1"
                >
                  <Icon className="mx-auto h-3 w-3" />
                </button>
              );
            })}
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Font Size (pt)">
              <input
                type="number"
                className={inputCls}
                defaultValue={first.fontSize}
                onChange={(e) => patchSelected({ fontSize: Number(e.target.value) || 11 })}
              />
            </Field>
            <Field label="Color">
              <input
                type="color"
                className="h-8 w-full rounded border border-border bg-surface"
                defaultValue={first.color}
                onChange={(e) => patchSelected({ color: e.target.value })}
              />
            </Field>
          </div>
          <FontPicker
            value={first.fontFamily}
            onChange={(f) => patchSelected({ fontFamily: f })}
          />
        </>
      )}

      <div className="pt-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
        Align
      </div>
      <div className="grid grid-cols-3 gap-1">
        {(
          [
            ["left", "Left"],
            ["center", "H-Center"],
            ["right", "Right"],
            ["top", "Top"],
            ["middle", "V-Center"],
            ["bottom", "Bottom"],
          ] as const
        ).map(([m, label]) => (
          <button
            key={m}
            onClick={() => alignSelected(m)}
            className="rounded border border-border px-2 py-1 text-[11px] hover:bg-muted"
          >
            {label}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-1">
        <button
          onClick={() => distributeSelected("h")}
          disabled={selectedBoxes.length < 3}
          className="rounded border border-border px-2 py-1 text-[11px] hover:bg-muted disabled:opacity-40"
        >
          Distribute H
        </button>
        <button
          onClick={() => distributeSelected("v")}
          disabled={selectedBoxes.length < 3}
          className="rounded border border-border px-2 py-1 text-[11px] hover:bg-muted disabled:opacity-40"
        >
          Distribute V
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2 pt-2">
        <button
          onClick={() => duplicateSelected()}
          className="rounded-md border border-border px-2 py-1.5 text-xs hover:bg-muted"
        >
          Duplicate
        </button>
        <button
          onClick={() => deleteSelected()}
          className="flex items-center justify-center gap-1 rounded-md border border-destructive px-2 py-1.5 text-xs text-destructive hover:bg-destructive/10"
        >
          <Trash2 className="h-3 w-3" /> Delete
        </button>
      </div>
      <div className="text-[10px] text-muted-foreground">
        Tip: Shift/Ctrl/Cmd-click to add or remove from selection. Drag on empty header/footer
        area to marquee-select. Ctrl+D duplicates, Delete removes.
      </div>
    </Section>
  );
}


function TextFormatting({
  box,
  onPatch,
}: {
  box: TextBox;
  onPatch: (p: Partial<TextBox>) => void;
}) {
  return (
    <>
      <Field label="Text">
        <textarea
          className={inputCls}
          rows={3}
          value={box.html.replace(/<br\/?>/g, "\n")}
          onChange={(e) =>
            onPatch({ html: e.target.value.replace(/\n/g, "<br/>") })
          }
        />
      </Field>

      <div className="flex gap-1">
        <button
          onClick={() => onPatch({ bold: !box.bold })}
          className={`flex-1 rounded border px-2 py-1 ${box.bold ? "border-primary bg-accent" : "border-border"}`}
        >
          <Bold className="mx-auto h-3 w-3" />
        </button>
        <button
          onClick={() => onPatch({ italic: !box.italic })}
          className={`flex-1 rounded border px-2 py-1 ${box.italic ? "border-primary bg-accent" : "border-border"}`}
        >
          <Italic className="mx-auto h-3 w-3" />
        </button>
      </div>

      <div className="flex gap-1">
        {(["left", "center", "right"] as const).map((a) => {
          const Icon = a === "left" ? AlignLeft : a === "center" ? AlignCenter : AlignRight;
          return (
            <button
              key={a}
              onClick={() => onPatch({ align: a })}
              className={`flex-1 rounded border px-2 py-1 ${box.align === a ? "border-primary bg-accent" : "border-border"}`}
            >
              <Icon className="mx-auto h-3 w-3" />
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-2 gap-2">
        <Field label="Font Size (pt)">
          <input
            type="number"
            className={inputCls}
            value={box.fontSize}
            onChange={(e) => onPatch({ fontSize: Number(e.target.value) || 11 })}
          />
        </Field>
        <Field label="Color">
          <input
            type="color"
            className="h-8 w-full rounded border border-border bg-surface"
            value={box.color}
            onChange={(e) => onPatch({ color: e.target.value })}
          />
        </Field>
      </div>

      <FontPicker
        value={box.fontFamily}
        onChange={(f) => onPatch({ fontFamily: f })}
      />
    </>
  );
}

function FontPicker({
  value,
  onChange,
}: {
  value: FontFamilyKey;
  onChange: (f: FontFamilyKey) => void;
}) {
  const { fontPrefs, markFontUsed, toggleFavouriteFont } = useLetterhead();
  const allKeys = Object.keys(FONT_FAMILY_LABELS) as FontFamilyKey[];
  const favs = fontPrefs.favourites.filter((f) => allKeys.includes(f));
  const recents = fontPrefs.recent.filter((f) => allKeys.includes(f));

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between">
        <span className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
          Font
        </span>
        <button
          type="button"
          onClick={() => toggleFavouriteFont(value)}
          className="text-[10px] text-primary hover:underline"
          title="Toggle favourite for this font"
        >
          {fontPrefs.favourites.includes(value) ? "★ Favourited" : "☆ Favourite"}
        </button>
      </div>
      <select
        className={inputCls}
        value={value}
        onChange={(e) => {
          const f = e.target.value as FontFamilyKey;
          onChange(f);
          markFontUsed(f);
        }}
      >
        {favs.length > 0 && (
          <optgroup label="★ Favourites">
            {favs.map((k) => (
              <option key={`fav-${k}`} value={k}>
                {FONT_FAMILY_LABELS[k]}
              </option>
            ))}
          </optgroup>
        )}
        {recents.length > 0 && (
          <optgroup label="Recently Used">
            {recents.map((k) => (
              <option key={`rec-${k}`} value={k}>
                {FONT_FAMILY_LABELS[k]}
              </option>
            ))}
          </optgroup>
        )}
        <optgroup label="All Fonts">
          {allKeys.map((k) => (
            <option key={k} value={k}>
              {FONT_FAMILY_LABELS[k]}
            </option>
          ))}
        </optgroup>
      </select>
    </div>
  );
}

function ImageFormatting({
  box,
  onPatch,
}: {
  box: ImageBox;
  onPatch: (p: Partial<ImageBox>) => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <>
      <div className="flex items-center gap-2">
        <img src={box.src} alt="" className="h-10 w-10 rounded border border-border object-contain" />
        <button
          onClick={() => ref.current?.click()}
          className="flex-1 rounded-md border border-border px-2 py-1.5 text-xs hover:bg-muted"
        >
          Replace image…
        </button>
        <input
          ref={ref}
          type="file"
          accept="image/png,image/jpeg,image/svg+xml"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            const reader = new FileReader();
            reader.onload = () => onPatch({ src: String(reader.result) });
            reader.readAsDataURL(f);
          }}
        />
      </div>
    </>
  );
}

const DECORATION_STYLES: { id: DecorationStyle; label: string }[] = [
  { id: "single", label: "Single Line" },
  { id: "double", label: "Double Line" },
  { id: "gold", label: "Gold Line" },
  { id: "minimal", label: "Minimal" },
  { id: "strip", label: "Solid Strip" },
  { id: "wave", label: "Wave" },
];

function DecorationFormatting({
  box,
  onPatch,
}: {
  box: DecorationBox;
  onPatch: (p: Partial<DecorationBox>) => void;
}) {
  return (
    <>
      <Field label="Style">
        <select
          className={inputCls}
          value={box.style}
          onChange={(e) => onPatch({ style: e.target.value as DecorationStyle })}
        >
          {DECORATION_STYLES.map((s) => (
            <option key={s.id} value={s.id}>
              {s.label}
            </option>
          ))}
        </select>
      </Field>

      <div className="grid grid-cols-2 gap-2">
        <Field label={box.gradientEnabled ? "Color A" : "Color"}>
          <input
            type="color"
            className="h-8 w-full rounded border border-border bg-surface"
            value={box.color}
            onChange={(e) => onPatch({ color: e.target.value })}
          />
        </Field>
        {box.gradientEnabled && (
          <Field label="Color B">
            <input
              type="color"
              className="h-8 w-full rounded border border-border bg-surface"
              value={box.gradientTo}
              onChange={(e) => onPatch({ gradientTo: e.target.value })}
            />
          </Field>
        )}
      </div>

      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={box.gradientEnabled}
          onChange={(e) => onPatch({ gradientEnabled: e.target.checked })}
        />
        <span>Enable gradient</span>
      </label>

      {box.gradientEnabled && (
        <Field label={`Gradient angle (${box.gradientAngle}°)`}>
          <input
            type="range"
            min={0}
            max={360}
            value={box.gradientAngle}
            onChange={(e) => onPatch({ gradientAngle: Number(e.target.value) })}
          />
        </Field>
      )}

      <Field label={`Thickness (${box.thickness.toFixed(2)} mm)`}>
        <input
          type="range"
          min={0.1}
          max={10}
          step={0.1}
          value={box.thickness}
          onChange={(e) => onPatch({ thickness: Number(e.target.value) })}
        />
      </Field>

      <Field label={`Opacity (${Math.round(box.opacity * 100)}%)`}>
        <input
          type="range"
          min={0}
          max={100}
          value={Math.round(box.opacity * 100)}
          onChange={(e) => onPatch({ opacity: Number(e.target.value) / 100 })}
        />
      </Field>
    </>
  );
}



// ---------------- Templates / page setup / page number / signature ----------------

function TemplatesSection() {
  const {
    templates,
    template,
    activeTemplateId,
    saveCurrentTemplate,
    saveAsTemplate,
    loadTemplate,
    newTemplate,
    removeTemplate,
    updateTemplate,
    importTemplate,
  } = useLetterhead();
  const importRef = useRef<HTMLInputElement>(null);

  const handleSaveAs = () => {
    const suggested = `${template.name || "Untitled"} (Copy)`;
    const name = window.prompt("Save as — new template name:", suggested);
    if (!name) return;
    saveAsTemplate(name.trim() || suggested);
  };

  const handleExport = () => {
    const data = JSON.stringify(template, null, 2);
    const blob = new Blob([data], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(template.name || "template").replace(/[^a-z0-9-_]+/gi, "_")}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const handleImport = (file: File | null) => {
    if (!file) return;
    const r = new FileReader();
    r.onload = () => {
      try {
        const parsed = JSON.parse(String(r.result));
        if (!parsed || typeof parsed !== "object" || !parsed.header || !parsed.footer) {
          window.alert("Could not import template — file is missing required template data.");
          return;
        }
        importTemplate(parsed);
      } catch {
        window.alert("Could not import template — invalid JSON file.");
      }
    };
    r.readAsText(file);
  };

  return (
    <>
      <Field label="Current Name">
        <input
          className={inputCls}
          value={template.name}
          onChange={(e) => updateTemplate({ name: e.target.value })}
        />
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <button
          onClick={() => saveCurrentTemplate(template.name)}
          className="rounded-md bg-primary px-2 py-1.5 text-xs font-medium text-primary-foreground hover:bg-primary-hover"
        >
          Save Template
        </button>
        <button
          onClick={handleSaveAs}
          className="rounded-md border border-border px-2 py-1.5 text-xs hover:bg-muted"
        >
          Save As…
        </button>
        <button
          onClick={newTemplate}
          className="rounded-md border border-border px-2 py-1.5 text-xs hover:bg-muted"
        >
          New Template
        </button>
        <button
          onClick={() => importRef.current?.click()}
          className="rounded-md border border-border px-2 py-1.5 text-xs hover:bg-muted"
        >
          Import…
        </button>
        <button
          onClick={handleExport}
          className="col-span-2 rounded-md border border-border px-2 py-1.5 text-xs hover:bg-muted"
        >
          Export Current
        </button>
        <input
          ref={importRef}
          type="file"
          accept=".json,application/json,text/plain"
          className="hidden"
          onChange={(e) => {
            handleImport(e.target.files?.[0] ?? null);
            if (importRef.current) importRef.current.value = "";
          }}
        />
      </div>

      <div className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
        Saved
      </div>
      <div className="space-y-1">
        {templates.length === 0 && (
          <div className="rounded-md border border-dashed border-border p-3 text-muted-foreground">
            No templates saved yet.
          </div>
        )}
        {templates.map((t) => (
          <div
            key={t.id}
            className={`flex items-center justify-between rounded-md border px-2 py-1.5 ${
              activeTemplateId === t.id ? "border-primary bg-accent" : "border-border"
            }`}
          >
            <button className="flex-1 truncate text-left" onClick={() => loadTemplate(t.id)}>
              {t.name}
            </button>
            <button
              onClick={() => removeTemplate(t.id)}
              className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-destructive"
            >
              <Trash2 className="h-3 w-3" />
            </button>
          </div>
        ))}
      </div>
    </>
  );
}


function PageSetupSection() {
  const { template, updatePageSetup } = useLetterhead();
  const { pageSetup } = template;
  return (
    <>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Size">
          <select
            className={inputCls}
            value={pageSetup.size}
            onChange={(e) => updatePageSetup({ size: e.target.value as PageSize })}
          >
            <option value="A4">A4</option>
            <option value="Letter">Letter</option>
          </select>
        </Field>
        <Field label="Orientation">
          <select
            className={inputCls}
            value={pageSetup.orientation}
            onChange={(e) => updatePageSetup({ orientation: e.target.value as Orientation })}
          >
            <option value="portrait">Portrait</option>
            <option value="landscape">Landscape</option>
          </select>
        </Field>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <Field label="Header Height (mm)">
          <input
            type="number"
            className={inputCls}
            value={pageSetup.headerHeight}
            onChange={(e) => updatePageSetup({ headerHeight: Number(e.target.value) || 0 })}
          />
        </Field>
        <Field label="Footer Height (mm)">
          <input
            type="number"
            className={inputCls}
            value={pageSetup.footerHeight}
            onChange={(e) => updatePageSetup({ footerHeight: Number(e.target.value) || 0 })}
          />
        </Field>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <Field label="Header on">
          <select
            className={inputCls}
            value={pageSetup.headerScope ?? "all"}
            onChange={(e) =>
              updatePageSetup({ headerScope: e.target.value as "all" | "firstOnly" | "exceptFirst" })
            }
          >
            <option value="all">All pages</option>
            <option value="firstOnly">First page only</option>
            <option value="exceptFirst">All except first</option>
          </select>
        </Field>
        <Field label="Footer on">
          <select
            className={inputCls}
            value={pageSetup.footerScope ?? "all"}
            onChange={(e) =>
              updatePageSetup({ footerScope: e.target.value as "all" | "firstOnly" | "exceptFirst" })
            }
          >
            <option value="all">All pages</option>
            <option value="firstOnly">First page only</option>
            <option value="exceptFirst">All except first</option>
          </select>
        </Field>
      </div>


      <div className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
        Margins (mm)
      </div>
      <div className="grid grid-cols-2 gap-2">
        {(["top", "right", "bottom", "left"] as const).map((k) => (
          <Field key={k} label={k.charAt(0).toUpperCase() + k.slice(1)}>
            <input
              type="number"
              className={inputCls}
              value={pageSetup.margins[k]}
              onChange={(e) =>
                updatePageSetup({ margins: { [k]: Number(e.target.value) || 0 } as never })
              }
            />
          </Field>
        ))}
      </div>
    </>
  );
}

function PageNumberSection() {
  const { template, updatePageNumber } = useLetterhead();
  const pn = template.pageNumber;
  return (
    <>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={pn.enabled}
          onChange={(e) => updatePageNumber({ enabled: e.target.checked })}
        />
        <span>Enable page numbers</span>
      </label>
      <Field label="Show on">
        <select
          className={inputCls}
          disabled={!pn.enabled}
          value={pn.scope}
          onChange={(e) => updatePageNumber({ scope: e.target.value as PageNumberScope })}
        >
          <option value="all">All pages</option>
          <option value="firstOnly">First page only</option>
          <option value="exceptFirst">All except first</option>
        </select>
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Location">
          <select
            className={inputCls}
            disabled={!pn.enabled}
            value={pn.location}
            onChange={(e) => updatePageNumber({ location: e.target.value as PageNumberLocation })}
          >
            <option value="header">Header</option>
            <option value="footer">Footer</option>
          </select>
        </Field>
        <Field label="Position">
          <select
            className={inputCls}
            disabled={!pn.enabled}
            value={pn.position}
            onChange={(e) => updatePageNumber({ position: e.target.value as PageNumberPosition })}
          >
            <option value="left">Left</option>
            <option value="center">Center</option>
            <option value="right">Right</option>
          </select>
        </Field>
      </div>
      <Field label="Format">
        <select
          className={inputCls}
          disabled={!pn.enabled}
          value={pn.format}
          onChange={(e) => updatePageNumber({ format: e.target.value as PageNumberFormat })}
        >
          <option value="n">1</option>
          <option value="page-n">Page 1</option>
          <option value="page-n-of-m">Page 1 of N</option>
        </select>
      </Field>
    </>
  );
}

function SignatureSection() {
  const { template, updateSignature } = useLetterhead();
  const s = template.signature;
  const fileRef = useRef<HTMLInputElement>(null);
  const onFile = (f: File | null) => {
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => updateSignature({ imageSrc: String(reader.result), mode: "image" });
    reader.readAsDataURL(f);
  };
  return (
    <>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={s.enabled}
          onChange={(e) => updateSignature({ enabled: e.target.checked })}
        />
        <span>Show signature block</span>
      </label>
      <Field label="Type">
        <select
          className={inputCls}
          disabled={!s.enabled}
          value={s.mode}
          onChange={(e) => updateSignature({ mode: e.target.value as "image" | "line" })}
        >
          <option value="line">Blank signature line</option>
          <option value="image">Signature image</option>
        </select>
      </Field>
      {s.mode === "image" && (
        <div className="flex items-center gap-2">
          <button
            onClick={() => fileRef.current?.click()}
            disabled={!s.enabled}
            className="rounded-md border border-border px-2 py-1 text-xs hover:bg-muted disabled:opacity-50"
          >
            Upload Image
          </button>
          {s.imageSrc && (
            <img src={s.imageSrc} alt="Signature preview" className="h-8 w-auto border" />
          )}
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={(e) => onFile(e.target.files?.[0] ?? null)}
          />
        </div>
      )}
      <Field label="Label">
        <input
          className={inputCls}
          disabled={!s.enabled}
          value={s.label}
          onChange={(e) => updateSignature({ label: e.target.value })}
        />
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Width (mm)">
          <input
            type="number"
            disabled={!s.enabled}
            className={inputCls}
            value={s.width}
            onChange={(e) => updateSignature({ width: Number(e.target.value) || 0 })}
          />
        </Field>
        <Field label="Height (mm)">
          <input
            type="number"
            disabled={!s.enabled}
            className={inputCls}
            value={s.height}
            onChange={(e) => updateSignature({ height: Number(e.target.value) || 0 })}
          />
        </Field>
      </div>
    </>
  );
}

function BackgroundSection({ region }: { region: Region }) {
  const { template, updateRegionBackground } = useLetterhead();
  const bg: RegionBackground =
    region === "header" ? template.headerBackground : template.footerBackground;
  const fileRef = useRef<HTMLInputElement>(null);
  const patch = (p: Partial<RegionBackground>) => updateRegionBackground(region, p);
  const onFile = (f: File | null) => {
    if (!f) return;
    const r = new FileReader();
    r.onload = () => patch({ imageSrc: String(r.result), kind: "image" });
    r.readAsDataURL(f);
  };

  return (
    <>
      <Field label="Type">
        <select
          className={inputCls}
          value={bg.kind}
          onChange={(e) => patch({ kind: e.target.value as RegionBackground["kind"] })}
        >
          <option value="none">None</option>
          <option value="solid">Solid color</option>
          <option value="gradient">Gradient</option>
          <option value="pattern">Pattern</option>
          <option value="image">Image</option>
        </select>
      </Field>

      {(bg.kind === "solid" || bg.kind === "gradient" || bg.kind === "pattern") && (
        <div className="grid grid-cols-2 gap-2">
          <Field label={bg.kind === "pattern" ? "Foreground" : "Color"}>
            <input
              type="color"
              className="h-8 w-full rounded border border-border"
              value={bg.color}
              onChange={(e) => patch({ color: e.target.value })}
            />
          </Field>
          {(bg.kind === "gradient" || bg.kind === "pattern") && (
            <Field label={bg.kind === "gradient" ? "Color 2" : "Background"}>
              <input
                type="color"
                className="h-8 w-full rounded border border-border"
                value={bg.gradientTo}
                onChange={(e) => patch({ gradientTo: e.target.value })}
              />
            </Field>
          )}
        </div>
      )}

      {bg.kind === "gradient" && (
        <Field label={`Angle (${bg.gradientAngle}°)`}>
          <input
            type="range"
            min={0}
            max={360}
            value={bg.gradientAngle}
            onChange={(e) => patch({ gradientAngle: Number(e.target.value) })}
          />
        </Field>
      )}

      {bg.kind === "pattern" && (
        <Field label="Pattern">
          <select
            className={inputCls}
            value={bg.pattern}
            onChange={(e) => patch({ pattern: e.target.value as RegionBackground["pattern"] })}
          >
            <option value="dots">Dots</option>
            <option value="grid">Grid</option>
            <option value="stripes">Horizontal Stripes</option>
            <option value="diag">Diagonal Stripes</option>
          </select>
        </Field>
      )}

      {bg.kind === "image" && (
        <div className="flex items-center gap-2">
          {bg.imageSrc && (
            <img
              src={bg.imageSrc}
              alt=""
              className="h-10 w-10 rounded border border-border object-cover"
            />
          )}
          <button
            onClick={() => fileRef.current?.click()}
            className="flex-1 rounded-md border border-border px-2 py-1.5 text-xs hover:bg-muted"
          >
            {bg.imageSrc ? "Replace image…" : "Upload image…"}
          </button>
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={(e) => onFile(e.target.files?.[0] ?? null)}
          />
        </div>
      )}

      {bg.kind !== "none" && (
        <Field label={`Opacity (${Math.round((bg.opacity ?? 1) * 100)}%)`}>
          <input
            type="range"
            min={0}
            max={100}
            value={Math.round((bg.opacity ?? 1) * 100)}
            onChange={(e) => patch({ opacity: Number(e.target.value) / 100 })}
          />
        </Field>
      )}
    </>
  );
}

// ---------------- Root sidebar ----------------

const COLLAPSED_ICONS: { icon: typeof LayoutTemplate; label: string }[] = [
  { icon: LayoutTemplate, label: "Templates" },
  { icon: PanelTop, label: "Header" },
  { icon: Boxes, label: "Blocks" },
  { icon: PanelBottom, label: "Footer" },
  { icon: Palette, label: "Background" },
  { icon: Settings2, label: "Page Setup" },
  { icon: Hash, label: "Page Number" },
  { icon: PenLine, label: "Signature" },
];

export function RightSidebar() {
  const { mode, template, applyHeaderPreset, applyFooterPreset, selection } = useLetterhead();
  const [collapsed, setCollapsed] = useState(false);
  // Declared before any early return to keep hook order stable across renders.
  const [regionTab, setRegionTab] = useState<Region>("header");

  const hydrated = useRef(false);

  useEffect(() => {
    setCollapsed(loadRightSidebarCollapsed());
    hydrated.current = true;
  }, []);

  useEffect(() => {
    if (hydrated.current) saveRightSidebarCollapsed(collapsed);
  }, [collapsed]);

  if (collapsed) {
    return (
      <aside className="flex w-12 flex-col items-center border-l bg-surface py-2">
        <button
          onClick={() => setCollapsed(false)}
          title="Expand sidebar"
          className="mb-2 flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground hover:bg-muted"
        >
          <ChevronsLeft className="h-4 w-4" />
        </button>
        <div className="flex flex-col gap-0.5">
          {COLLAPSED_ICONS.map(({ icon: Icon, label }) => (
            <button
              key={label}
              onClick={() => setCollapsed(false)}
              title={label}
              className="flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground hover:bg-muted"
            >
              <Icon className="h-4 w-4" />
            </button>
          ))}
        </div>
      </aside>
    );
  }

  // Context-aware focus derived from existing selection + mode.
  // Only new state: a local Header/Footer tab used ONLY when nothing is
  // selected in designer mode (needed to disambiguate the two regions).



  const focus: "headerObject" | "footerObject" | "header" | "footer" | "body" =
    selection?.kind === "headerBox"
      ? "headerObject"
      : selection?.kind === "footerBox"
        ? "footerObject"
        : mode === "editor"
          ? "body"
          : regionTab;

  const headerLabel =
    focus === "headerObject"
      ? "Header Object"
      : focus === "footerObject"
        ? "Footer Object"
        : focus === "header"
          ? "Header Properties"
          : focus === "footer"
            ? "Footer Properties"
            : "Document Properties";

  return (
    <aside className="flex w-80 flex-col overflow-y-auto border-l bg-surface">
      <div className="flex items-center justify-between border-b bg-surface px-3 py-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          {headerLabel}
        </span>
        <button
          onClick={() => setCollapsed(true)}
          title="Collapse sidebar"
          className="flex h-7 w-7 items-center justify-center rounded-md text-muted-foreground hover:bg-muted"
        >
          <ChevronsRight className="h-4 w-4" />
        </button>
      </div>

      {!selection && mode === "designer" && (
        <div className="flex gap-1 border-b bg-surface-muted/40 px-2 py-1.5 text-xs">
          {(["header", "footer"] as const).map((r) => (
            <button
              key={r}
              onClick={() => setRegionTab(r)}
              className={`flex-1 rounded-md px-2 py-1 font-medium capitalize ${
                regionTab === r
                  ? "bg-surface text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {r}
            </button>
          ))}
        </div>
      )}

      {focus === "headerObject" || focus === "footerObject" ? (
        <SelectedFormattingBranch />

      ) : focus === "header" ? (
        <>
          <Section title="Templates" defaultOpen storageKey="header.templates">
            <TemplatesSection />
          </Section>
          <Section title="Header Layouts" storageKey="header.presets">
            <PresetGallery
              presets={HEADER_PRESETS}
              activeId={template.headerPresetId}
              onSelect={applyHeaderPreset}
            />
          </Section>
          <Section title="Header Background" storageKey="header.background">
            <BackgroundSection region="header" />
          </Section>
          <Section title="Header Elements" storageKey="header.elements">
            <RegionToolbox region="header" />
            <div className="pt-2">
              <BlocksPanel region="header" />
            </div>
          </Section>
          <Section title="Customize" storageKey="header.customize">
            <CustomizePicker defaultTarget="header" />
          </Section>
          <Section title="Header Height" storageKey="header.height">
            <HeaderHeightField />
          </Section>
        </>
      ) : focus === "footer" ? (
        <>
          <Section title="Templates" defaultOpen storageKey="footer.templates">
            <TemplatesSection />
          </Section>
          <Section title="Footer Layouts" storageKey="footer.presets">
            <PresetGallery
              presets={FOOTER_PRESETS}
              activeId={template.footerPresetId}
              onSelect={applyFooterPreset}
            />
          </Section>
          <Section title="Footer Background" storageKey="footer.background">
            <BackgroundSection region="footer" />
          </Section>
          <Section title="Footer Elements" storageKey="footer.elements">
            <RegionToolbox region="footer" />
            <div className="pt-2">
              <BlocksPanel region="footer" />
            </div>
          </Section>
          <Section title="Customize" storageKey="footer.customize">
            <CustomizePicker defaultTarget="footer" />
          </Section>
          <Section title="Footer Height" storageKey="footer.height">
            <FooterHeightField />
          </Section>
          <Section title="Page Number" storageKey="footer.pageNumber">
            <PageNumberSection />
          </Section>
        </>
      ) : (
        <>
          <Section title="Templates" defaultOpen storageKey="body.templates">
            <TemplatesSection />
          </Section>
          <Section title="Page Setup" storageKey="body.pageSetup">
            <PageSetupSection />
          </Section>
          <Section title="Customize" storageKey="body.customize">
            <CustomizePicker defaultTarget="body" />
          </Section>
          <Section title="Signature" storageKey="body.signature">
            <SignatureSection />
          </Section>
        </>
      )}

    </aside>
  );
}

function HeaderHeightField() {
  const { template, updatePageSetup } = useLetterhead();
  return (
    <Field label="Header Height (mm)">
      <input
        type="number"
        className={inputCls}
        value={template.pageSetup.headerHeight}
        onChange={(e) => updatePageSetup({ headerHeight: Number(e.target.value) || 0 })}
      />
    </Field>
  );
}

function FooterHeightField() {
  const { template, updatePageSetup } = useLetterhead();
  return (
    <Field label="Footer Height (mm)">
      <input
        type="number"
        className={inputCls}
        value={template.pageSetup.footerHeight}
        onChange={(e) => updatePageSetup({ footerHeight: Number(e.target.value) || 0 })}
      />
    </Field>
  );
}

function CustomizePicker({ defaultTarget }: { defaultTarget: CustomizeTarget }) {
  const { template, addBoxes, headerLocked, footerLocked } = useLetterhead();
  const [target, setTarget] = useState<CustomizeTarget>(defaultTarget);
  const [category, setCategory] = useState<CustomizeCategory>("decorative");

  const contentW =
    PAGE_DIMENSIONS[template.pageSetup.size].w -
    template.pageSetup.margins.left -
    template.pageSetup.margins.right;

  const items = CUSTOMIZE_ITEMS.filter((i) => i.category === category);
  const disabled =
    (target === "header" && headerLocked) ||
    (target === "footer" && footerLocked);

  const insert = (id: string) => {
    const item = CUSTOMIZE_ITEMS.find((i) => i.id === id);
    if (!item) return;
    if (target === "header" && item.buildBoxes) {
      addBoxes("header", item.buildBoxes(contentW, template.pageSetup.headerHeight));
      return;
    }
    if (target === "footer" && item.buildBoxes) {
      addBoxes("footer", item.buildBoxes(contentW, template.pageSetup.footerHeight));
      return;
    }
    if (target === "body" && item.buildBodyHtml) {
      const raw = item.buildBodyHtml(contentW);
      const html = item.editable ? raw : wrapBodyEmbed(raw);
      window.dispatchEvent(
        new CustomEvent(INSERT_BODY_HTML_EVENT, { detail: { html } }),
      );
    }
  };

  return (
    <div className="space-y-3">
      <Field label="Insert into">
        <div className="grid grid-cols-3 gap-1">
          {(["header", "footer", "body"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTarget(t)}
              className={`rounded-md border px-2 py-1 text-[11px] font-medium capitalize ${
                target === t
                  ? "border-primary bg-accent text-foreground"
                  : "border-border text-muted-foreground hover:bg-muted"
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </Field>

      <div className="flex flex-wrap gap-1">
        {CUSTOMIZE_CATEGORIES.map((c) => {
          const count = CUSTOMIZE_ITEMS.filter((i) => i.category === c.id).length;
          const active = category === c.id;
          return (
            <button
              key={c.id}
              disabled={count === 0}
              onClick={() => setCategory(c.id)}
              title={count === 0 ? "Coming soon" : c.label}
              className={`rounded-md border px-2 py-1 text-[11px] font-medium ${
                active
                  ? "border-primary bg-accent text-foreground"
                  : "border-border text-muted-foreground hover:bg-muted"
              } disabled:opacity-40`}
            >
              {c.label}
              {count > 0 && (
                <span className="ml-1 text-[10px] text-muted-foreground">
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {items.length === 0 ? (
        <p className="rounded-md border border-dashed border-border p-3 text-[11px] text-muted-foreground">
          More assets arrive in the next sprint.
        </p>
      ) : (
        <div className="grid grid-cols-2 gap-1.5">
          {items.map((item) => (
            <button
              key={item.id}
              disabled={disabled}
              onClick={() => insert(item.id)}
              className="rounded-md border border-border bg-surface px-2 py-1.5 text-left text-[11px] font-medium hover:border-primary hover:bg-accent disabled:opacity-40"
              title={`Insert ${item.name} into ${target}`}
            >
              {item.name}
            </button>
          ))}
        </div>
      )}

      {target === "body" && (
        <p className="text-[10px] leading-tight text-muted-foreground">
          Body inserts are placed at the cursor as protected blocks — normal
          typing won't break them. Select the block and press Delete to remove.
        </p>
      )}
    </div>
  );
}





