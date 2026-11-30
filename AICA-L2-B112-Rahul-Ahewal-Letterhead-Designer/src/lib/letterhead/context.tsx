import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type {
  AppMode,
  BoxElement,
  DecorationBox,
  FontFamilyKey,
  ImageBox,
  LetterheadTemplate,
  PageNumberSettings,
  PageSetup,
  Region,
  Selection,
  SelectionItem,
  SignatureSettings,
  TextBox,
} from "./types";
import { PAGE_DIMENSIONS } from "./defaults";

import { createBlankTemplate, migrateTemplate } from "./defaults";
import { findFooterPreset, findHeaderPreset } from "./presets";
import {
  deleteTemplate as delTpl,
  loadActiveTemplateId,
  loadDocumentBody,
  loadFontPrefs,
  loadTemplates,
  saveDocumentBody,
  saveFontPrefs,
  setActiveTemplateId,
  upsertTemplate,
} from "./storage";

type FontPrefs = { recent: FontFamilyKey[]; favourites: FontFamilyKey[] };

type Ctx = {
  mode: AppMode;
  setMode: (m: AppMode) => void;

  templates: LetterheadTemplate[];
  template: LetterheadTemplate;
  activeTemplateId: string | null;

  headerLocked: boolean;
  footerLocked: boolean;
  setHeaderLocked: (b: boolean) => void;
  setFooterLocked: (b: boolean) => void;

  selection: Selection;
  select: (s: Selection) => void;
  multiSelection: SelectionItem[];
  toggleSelect: (item: SelectionItem) => void;
  selectMany: (items: SelectionItem[]) => void;
  isItemSelected: (item: SelectionItem) => boolean;
  clearSelection: () => void;
  patchSelected: (patch: Partial<TextBox> & Partial<ImageBox> & Partial<DecorationBox>) => void;
  moveSelectedBy: (dxMm: number, dyMm: number) => void;
  duplicateSelected: () => void;
  deleteSelected: () => void;
  alignSelected: (mode: "left" | "right" | "center" | "top" | "bottom" | "middle") => void;
  distributeSelected: (axis: "h" | "v") => void;
  groupSelected: () => void;
  ungroupSelected: () => void;



  documentBody: string;
  setDocumentBody: (html: string) => void;

  updateTemplate: (patch: Partial<LetterheadTemplate>) => void;
  updatePageSetup: (patch: Partial<PageSetup>) => void;
  updatePageNumber: (patch: Partial<PageNumberSettings>) => void;
  updateSignature: (patch: Partial<SignatureSettings>) => void;
  updateRegionBackground: (region: Region, patch: Partial<import("./types").RegionBackground>) => void;

  applyHeaderPreset: (presetId: string) => void;
  applyFooterPreset: (presetId: string) => void;

  addBox: (region: Region, box: BoxElement) => void;
  addBoxes: (region: Region, boxes: BoxElement[]) => void;
  updateBox: (
    region: Region,
    id: string,
    patch: Partial<TextBox> & Partial<ImageBox> & Partial<DecorationBox>,
  ) => void;
  removeBox: (region: Region, id: string) => void;
  reorderBox: (region: Region, id: string, dir: "up" | "down") => void;
  duplicateBox: (region: Region, id: string) => void;
  toggleBoxHidden: (region: Region, id: string) => void;

  saveCurrentTemplate: (name?: string) => void;
  saveAsTemplate: (name: string) => void;
  importTemplate: (incoming: LetterheadTemplate) => void;
  loadTemplate: (id: string) => void;
  newTemplate: () => void;
  removeTemplate: (id: string) => void;


  // History
  undo: () => void;
  redo: () => void;
  canUndo: boolean;
  canRedo: boolean;
  beginBatch: () => void;
  endBatch: () => void;

  // Font prefs
  fontPrefs: FontPrefs;
  markFontUsed: (f: FontFamilyKey) => void;
  toggleFavouriteFont: (f: FontFamilyKey) => void;
};

const LetterheadCtx = createContext<Ctx | null>(null);

const HISTORY_LIMIT = 100;

export function LetterheadProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<AppMode>("designer");
  const [templates, setTemplates] = useState<LetterheadTemplate[]>([]);
  const [template, setTemplateRaw] = useState<LetterheadTemplate>(() => createBlankTemplate());
  const [activeTemplateId, setActive] = useState<string | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [multiSelection, setMultiSelection] = useState<SelectionItem[]>([]);

  const [documentBody, setDocumentBodyState] = useState("");
  const [headerLocked, setHeaderLocked] = useState(false);
  const [footerLocked, setFooterLocked] = useState(false);
  const [fontPrefs, setFontPrefs] = useState<FontPrefs>({ recent: [], favourites: [] });

  const templateRef = useRef(template);
  templateRef.current = template;

  const historyRef = useRef<{ past: LetterheadTemplate[]; future: LetterheadTemplate[] }>({
    past: [],
    future: [],
  });
  const batchDepthRef = useRef(0);
  const batchBaselineRef = useRef<LetterheadTemplate | null>(null);
  const [, forceRender] = useReducer((x: number) => x + 1, 0);

  const pushHistory = useCallback((snapshot: LetterheadTemplate) => {
    historyRef.current.past.push(snapshot);
    if (historyRef.current.past.length > HISTORY_LIMIT) historyRef.current.past.shift();
    historyRef.current.future = [];
  }, []);

  const clearHistory = useCallback(() => {
    historyRef.current = { past: [], future: [] };
    forceRender();
  }, []);

  const setTemplate = useCallback(
    (updater: (t: LetterheadTemplate) => LetterheadTemplate) => {
      setTemplateRaw((prev) => {
        if (batchDepthRef.current === 0) pushHistory(prev);
        return updater(prev);
      });
      forceRender();
    },
    [pushHistory],
  );

  const beginBatch = useCallback(() => {
    if (batchDepthRef.current === 0) batchBaselineRef.current = templateRef.current;
    batchDepthRef.current++;
  }, []);

  const endBatch = useCallback(() => {
    batchDepthRef.current = Math.max(0, batchDepthRef.current - 1);
    if (batchDepthRef.current === 0 && batchBaselineRef.current) {
      if (batchBaselineRef.current !== templateRef.current) {
        pushHistory(batchBaselineRef.current);
      }
      batchBaselineRef.current = null;
      forceRender();
    }
  }, [pushHistory]);

  const undo = useCallback(() => {
    const past = historyRef.current.past;
    if (past.length === 0) return;
    const prev = past.pop()!;
    historyRef.current.future.push(templateRef.current);
    setTemplateRaw(prev);
    forceRender();
  }, []);

  const redo = useCallback(() => {
    const fut = historyRef.current.future;
    if (fut.length === 0) return;
    const next = fut.pop()!;
    historyRef.current.past.push(templateRef.current);
    setTemplateRaw(next);
    forceRender();
  }, []);

  const canUndo = historyRef.current.past.length > 0;
  const canRedo = historyRef.current.future.length > 0;

  useEffect(() => {
    const list = loadTemplates();
    setTemplates(list);
    const activeId = loadActiveTemplateId();
    if (activeId) {
      const found = list.find((t) => t.id === activeId);
      if (found) {
        setTemplateRaw(migrateTemplate(found));
        setActive(activeId);
      }
    }
    setDocumentBodyState(loadDocumentBody());
    setFontPrefs(loadFontPrefs());
    clearHistory();
  }, [clearHistory]);

  useEffect(() => {
    if (mode === "editor") {
      setHeaderLocked(true);
      setFooterLocked(true);
    } else {
      setHeaderLocked(false);
      setFooterLocked(false);
    }
  }, [mode]);

  // Object clipboard (in-memory)
  const clipboardRef = useRef<BoxElement | null>(null);
  const selectionRef = useRef<Selection>(null);
  selectionRef.current = selection;
  const multiRef = useRef<SelectionItem[]>([]);
  multiRef.current = multiSelection;

  // Helper: given a list of selection items, expand to include every box that
  // shares a groupId with any of them (based on current template).
  const expandGroups = useCallback((items: SelectionItem[]): SelectionItem[] => {
    if (items.length === 0) return items;
    const t = templateRef.current;
    const findBox = (it: SelectionItem) => {
      const list = it.kind === "headerBox" ? t.header : t.footer;
      return list.find((b) => b.id === it.id);
    };
    const groupIds = new Set<string>();
    for (const it of items) {
      const b = findBox(it);
      if (b?.groupId) groupIds.add(b.groupId);
    }
    if (groupIds.size === 0) return items;
    const seen = new Set(items.map((i) => `${i.kind}:${i.id}`));
    const merged = [...items];
    for (const b of t.header) {
      if (b.groupId && groupIds.has(b.groupId) && !seen.has(`headerBox:${b.id}`)) {
        seen.add(`headerBox:${b.id}`);
        merged.push({ kind: "headerBox", id: b.id });
      }
    }
    for (const b of t.footer) {
      if (b.groupId && groupIds.has(b.groupId) && !seen.has(`footerBox:${b.id}`)) {
        seen.add(`footerBox:${b.id}`);
        merged.push({ kind: "footerBox", id: b.id });
      }
    }
    return merged;
  }, []);

  const select = useCallback((s: Selection) => {
    setSelection(s);
    if (!s) {
      setMultiSelection([]);
      return;
    }
    setMultiSelection(expandGroups([{ kind: s.kind, id: s.id }]));
  }, [expandGroups]);
  const clearSelection = useCallback(() => {
    setSelection(null);
    setMultiSelection([]);
  }, []);
  const toggleSelect = useCallback((item: SelectionItem) => {
    setMultiSelection((prev) => {
      const exists = prev.some((p) => p.id === item.id && p.kind === item.kind);
      const base = exists
        ? prev.filter((p) => !(p.id === item.id && p.kind === item.kind))
        : [...prev, item];
      const next = exists ? base : expandGroups(base);
      setSelection(next.length ? next[next.length - 1] : null);
      return next;
    });
  }, [expandGroups]);
  const selectMany = useCallback((items: SelectionItem[]) => {
    const next = expandGroups(items);
    setMultiSelection(next);
    setSelection(next.length ? next[next.length - 1] : null);
  }, [expandGroups]);
  const isItemSelected = useCallback(
    (item: SelectionItem) =>
      multiRef.current.some((p) => p.id === item.id && p.kind === item.kind),
    [],
  );



  const setDocumentBody = useCallback((html: string) => {
    setDocumentBodyState(html);
    saveDocumentBody(html);
  }, []);

  const updateTemplate = useCallback(
    (patch: Partial<LetterheadTemplate>) => setTemplate((t) => ({ ...t, ...patch })),
    [setTemplate],
  );

  const updatePageSetup = useCallback(
    (patch: Partial<PageSetup>) =>
      setTemplate((t) => ({
        ...t,
        pageSetup: {
          ...t.pageSetup,
          ...patch,
          margins: { ...t.pageSetup.margins, ...(patch.margins ?? {}) },
        },
      })),
    [setTemplate],
  );

  const updatePageNumber = useCallback(
    (patch: Partial<PageNumberSettings>) =>
      setTemplate((t) => ({ ...t, pageNumber: { ...t.pageNumber, ...patch } })),
    [setTemplate],
  );

  const updateSignature = useCallback(
    (patch: Partial<SignatureSettings>) =>
      setTemplate((t) => ({ ...t, signature: { ...t.signature, ...patch } })),
    [setTemplate],
  );

  const updateRegionBackground = useCallback(
    (region: Region, patch: Partial<import("./types").RegionBackground>) =>
      setTemplate((t) =>
        region === "header"
          ? { ...t, headerBackground: { ...t.headerBackground, ...patch } }
          : { ...t, footerBackground: { ...t.footerBackground, ...patch } },
      ),
    [setTemplate],
  );

  const applyHeaderPreset = useCallback(
    (presetId: string) => {
      const preset = findHeaderPreset(presetId);
      if (!preset) return;
      setTemplate((t) => ({ ...t, header: preset.build(), headerPresetId: preset.id }));
      setSelection(null);
    },
    [setTemplate],
  );

  const applyFooterPreset = useCallback(
    (presetId: string) => {
      const preset = findFooterPreset(presetId);
      if (!preset) return;
      setTemplate((t) => ({ ...t, footer: preset.build(), footerPresetId: preset.id }));
      setSelection(null);
    },
    [setTemplate],
  );

  const addBox = useCallback(
    (region: Region, box: BoxElement) => {
      setTemplate((t) =>
        region === "header"
          ? { ...t, header: [...t.header, box] }
          : { ...t, footer: [...t.footer, box] },
      );
      setSelection({ kind: region === "header" ? "headerBox" : "footerBox", id: box.id });
    },
    [setTemplate],
  );

  const addBoxes = useCallback(
    (region: Region, boxes: BoxElement[]) => {
      if (boxes.length === 0) return;
      setTemplate((t) =>
        region === "header"
          ? { ...t, header: [...t.header, ...boxes] }
          : { ...t, footer: [...t.footer, ...boxes] },
      );
      const last = boxes[boxes.length - 1];
      setSelection({ kind: region === "header" ? "headerBox" : "footerBox", id: last.id });
    },
    [setTemplate],
  );

  const updateBox = useCallback(
    (
      region: Region,
      id: string,
      patch: Partial<TextBox> & Partial<ImageBox> & Partial<DecorationBox>,
    ) => {
      setTemplate((t) => {
        const list = region === "header" ? t.header : t.footer;
        const next = list.map((b) => (b.id === id ? ({ ...b, ...patch } as BoxElement) : b));
        return region === "header" ? { ...t, header: next } : { ...t, footer: next };
      });
    },
    [setTemplate],
  );

  const removeBox = useCallback(
    (region: Region, id: string) => {
      setTemplate((t) =>
        region === "header"
          ? { ...t, header: t.header.filter((b) => b.id !== id) }
          : { ...t, footer: t.footer.filter((b) => b.id !== id) },
      );
      setSelection((s) => {
        if (!s) return s;
        if (region === "header" && s.kind === "headerBox" && s.id === id) return null;
        if (region === "footer" && s.kind === "footerBox" && s.id === id) return null;
        return s;
      });
    },
    [setTemplate],
  );

  const reorderBox = useCallback(
    (region: Region, id: string, dir: "up" | "down") => {
      setTemplate((t) => {
        const list = region === "header" ? [...t.header] : [...t.footer];
        const i = list.findIndex((b) => b.id === id);
        if (i < 0) return t;
        const j = dir === "up" ? i - 1 : i + 1;
        if (j < 0 || j >= list.length) return t;
        [list[i], list[j]] = [list[j], list[i]];
        return region === "header" ? { ...t, header: list } : { ...t, footer: list };
      });
    },
    [setTemplate],
  );

  const duplicateBox = useCallback(
    (region: Region, id: string) => {
      setTemplate((t) => {
        const list = region === "header" ? t.header : t.footer;
        const src = list.find((b) => b.id === id);
        if (!src) return t;
        const copy: BoxElement = {
          ...(src as BoxElement),
          id: crypto.randomUUID(),
          x: Math.min(src.x + 4, 200),
          y: Math.min(src.y + 4, 200),
        };
        const next = [...list, copy];
        return region === "header" ? { ...t, header: next } : { ...t, footer: next };
      });
    },
    [setTemplate],
  );

  const toggleBoxHidden = useCallback(
    (region: Region, id: string) => {
      setTemplate((t) => {
        const list = region === "header" ? t.header : t.footer;
        const next = list.map((b) =>
          b.id === id ? ({ ...b, hidden: !b.hidden } as BoxElement) : b,
        );
        return region === "header" ? { ...t, header: next } : { ...t, footer: next };
      });
    },
    [setTemplate],
  );

  const saveCurrentTemplate = useCallback(
    (name?: string) => {
      const toSave = name ? { ...templateRef.current, name } : templateRef.current;
      const saved = upsertTemplate(toSave);
      setTemplateRaw(saved);
      setTemplates(loadTemplates());
      setActive(saved.id);
      setActiveTemplateId(saved.id);
    },
    [],
  );

  const saveAsTemplate = useCallback((name: string) => {
    const copy: LetterheadTemplate = {
      ...templateRef.current,
      id: crypto.randomUUID(),
      name,
    };
    const saved = upsertTemplate(copy);
    setTemplateRaw(saved);
    setTemplates(loadTemplates());
    setActive(saved.id);
    setActiveTemplateId(saved.id);
  }, []);

  const importTemplate = useCallback((incoming: LetterheadTemplate) => {
    const migrated = migrateTemplate({
      ...incoming,
      id: crypto.randomUUID(),
      name: incoming?.name ? `${incoming.name} (Imported)` : "Imported Template",
    });
    const saved = upsertTemplate(migrated);
    setTemplateRaw(saved);
    setTemplates(loadTemplates());
    setActive(saved.id);
    setActiveTemplateId(saved.id);
    setSelection(null);
    clearHistory();
  }, [clearHistory]);


  const loadTemplate = useCallback(
    (id: string) => {
      const list = loadTemplates();
      const found = list.find((t) => t.id === id);
      if (!found) return;
      setTemplateRaw(migrateTemplate(found));
      setActive(id);
      setActiveTemplateId(id);
      setSelection(null);
      clearHistory();
    },
    [clearHistory],
  );

  const newTemplate = useCallback(() => {
    const fresh = createBlankTemplate();
    setTemplateRaw(fresh);
    setActive(null);
    setActiveTemplateId(null);
    setSelection(null);
    clearHistory();
  }, [clearHistory]);

  const removeTemplate = useCallback(
    (id: string) => {
      delTpl(id);
      setTemplates(loadTemplates());
      if (activeTemplateId === id) {
        setActive(null);
        setTemplateRaw(createBlankTemplate());
        clearHistory();
      }
    },
    [activeTemplateId, clearHistory],
  );

  const markFontUsed = useCallback((f: FontFamilyKey) => {
    setFontPrefs((prev) => {
      const recent = [f, ...prev.recent.filter((x) => x !== f)].slice(0, 6);
      const next = { ...prev, recent };
      saveFontPrefs(next);
      return next;
    });
  }, []);

  const toggleFavouriteFont = useCallback((f: FontFamilyKey) => {
    setFontPrefs((prev) => {
      const has = prev.favourites.includes(f);
      const favourites = has ? prev.favourites.filter((x) => x !== f) : [...prev.favourites, f];
      const next = { ...prev, favourites };
      saveFontPrefs(next);
      return next;
    });
  }, []);

  // ---- Object-level Copy / Paste / Cut / Delete / Nudge + shortcuts ----
  const getSelectedBox = useCallback((): { region: Region; box: BoxElement } | null => {
    const s = selectionRef.current;
    if (!s) return null;
    const region: Region = s.kind === "headerBox" ? "header" : "footer";
    const list = region === "header" ? templateRef.current.header : templateRef.current.footer;
    const box = list.find((b) => b.id === s.id);
    return box ? { region, box } : null;
  }, []);

  const copySelection = useCallback(() => {
    const sel = getSelectedBox();
    if (sel) clipboardRef.current = sel.box;
  }, [getSelectedBox]);

  const pasteClipboard = useCallback(() => {
    const src = clipboardRef.current;
    if (!src) return;
    const sel = selectionRef.current;
    const region: Region = sel?.kind === "footerBox" ? "footer" : "header";
    const copy: BoxElement = {
      ...(src as BoxElement),
      id: crypto.randomUUID(),
      x: Math.min(src.x + 4, 200),
      y: Math.min(src.y + 4, 200),
    };
    setTemplate((t) =>
      region === "header"
        ? { ...t, header: [...t.header, copy] }
        : { ...t, footer: [...t.footer, copy] },
    );
    setSelection({ kind: region === "header" ? "headerBox" : "footerBox", id: copy.id });
  }, [setTemplate]);

  const cutSelection = useCallback(() => {
    const sel = getSelectedBox();
    if (!sel) return;
    clipboardRef.current = sel.box;
    setTemplate((t) =>
      sel.region === "header"
        ? { ...t, header: t.header.filter((b) => b.id !== sel.box.id) }
        : { ...t, footer: t.footer.filter((b) => b.id !== sel.box.id) },
    );
    setSelection(null);
  }, [getSelectedBox, setTemplate]);

  const deleteSelection = useCallback(() => {
    const sel = getSelectedBox();
    if (!sel) return;
    setTemplate((t) =>
      sel.region === "header"
        ? { ...t, header: t.header.filter((b) => b.id !== sel.box.id) }
        : { ...t, footer: t.footer.filter((b) => b.id !== sel.box.id) },
    );
    setSelection(null);
  }, [getSelectedBox, setTemplate]);

  const nudgeSelection = useCallback(
    (dx: number, dy: number) => {
      const sel = getSelectedBox();
      if (!sel) return;
      setTemplate((t) => {
        const list = sel.region === "header" ? t.header : t.footer;
        const next = list.map((b) =>
          b.id === sel.box.id
            ? ({ ...b, x: Math.max(0, b.x + dx), y: Math.max(0, b.y + dy) } as BoxElement)
            : b,
        );
        return sel.region === "header" ? { ...t, header: next } : { ...t, footer: next };
      });
    },
    [getSelectedBox, setTemplate],
  );

  // ---- Multi-selection group helpers ----
  const getRegionDims = useCallback(() => {
    const t = templateRef.current;
    const pageW = PAGE_DIMENSIONS[t.pageSetup.size].w;
    const contentW = pageW - t.pageSetup.margins.left - t.pageSetup.margins.right;
    return {
      contentW,
      header: t.pageSetup.headerHeight,
      footer: t.pageSetup.footerHeight,
    };
  }, []);

  const mapSelected = useCallback(
    (fn: (region: Region, b: BoxElement) => BoxElement) => {
      const ids = new Set(multiRef.current.map((m) => `${m.kind}:${m.id}`));
      setTemplate((t) => ({
        ...t,
        header: t.header.map((b) => (ids.has(`headerBox:${b.id}`) ? fn("header", b) : b)),
        footer: t.footer.map((b) => (ids.has(`footerBox:${b.id}`) ? fn("footer", b) : b)),
      }));
    },
    [setTemplate],
  );

  const patchSelected = useCallback(
    (patch: Partial<TextBox> & Partial<ImageBox> & Partial<DecorationBox>) => {
      mapSelected((_r, b) => ({ ...b, ...patch } as BoxElement));
    },
    [mapSelected],
  );

  const moveSelectedBy = useCallback(
    (dxMm: number, dyMm: number) => {
      const dims = getRegionDims();
      mapSelected((region, b) => {
        const regionH = region === "header" ? dims.header : dims.footer;
        return {
          ...b,
          x: Math.max(0, Math.min(dims.contentW - b.width, b.x + dxMm)),
          y: Math.max(0, Math.min(regionH - b.height, b.y + dyMm)),
        };
      });
    },
    [getRegionDims, mapSelected],
  );

  const deleteSelected = useCallback(() => {
    const items = multiRef.current;
    if (items.length === 0) return;
    const hIds = new Set(items.filter((i) => i.kind === "headerBox").map((i) => i.id));
    const fIds = new Set(items.filter((i) => i.kind === "footerBox").map((i) => i.id));
    setTemplate((t) => ({
      ...t,
      header: t.header.filter((b) => !hIds.has(b.id)),
      footer: t.footer.filter((b) => !fIds.has(b.id)),
    }));
    setSelection(null);
    setMultiSelection([]);
  }, [setTemplate]);

  const duplicateSelected = useCallback(() => {
    const items = multiRef.current;
    if (items.length === 0) return;
    const newItems: SelectionItem[] = [];
    // Preserve group relationships: remap each old groupId → new groupId.
    const groupIdMap = new Map<string, string>();
    setTemplate((t) => {
      const dup = (region: Region, list: BoxElement[]): BoxElement[] => {
        const copies: BoxElement[] = [];
        for (const it of items) {
          if ((it.kind === "headerBox") !== (region === "header")) continue;
          const src = list.find((b) => b.id === it.id);
          if (!src) continue;
          let newGroupId = src.groupId;
          if (src.groupId) {
            const existing = groupIdMap.get(src.groupId);
            if (existing) newGroupId = existing;
            else {
              newGroupId = crypto.randomUUID();
              groupIdMap.set(src.groupId, newGroupId);
            }
          }
          const copy: BoxElement = {
            ...(src as BoxElement),
            id: crypto.randomUUID(),
            x: Math.min(src.x + 4, 200),
            y: Math.min(src.y + 4, 200),
            groupId: newGroupId,
          };
          copies.push(copy);
          newItems.push({ kind: region === "header" ? "headerBox" : "footerBox", id: copy.id });
        }
        return [...list, ...copies];
      };
      return { ...t, header: dup("header", t.header), footer: dup("footer", t.footer) };
    });
    if (newItems.length) {
      setMultiSelection(newItems);
      setSelection(newItems[newItems.length - 1]);
    }
  }, [setTemplate]);

  const groupSelected = useCallback(() => {
    const items = multiRef.current;
    if (items.length < 2) return;
    const groupId = crypto.randomUUID();
    const ids = new Set(items.map((i) => `${i.kind}:${i.id}`));
    setTemplate((t) => ({
      ...t,
      header: t.header.map((b) =>
        ids.has(`headerBox:${b.id}`) ? ({ ...b, groupId } as BoxElement) : b,
      ),
      footer: t.footer.map((b) =>
        ids.has(`footerBox:${b.id}`) ? ({ ...b, groupId } as BoxElement) : b,
      ),
    }));
  }, [setTemplate]);

  const ungroupSelected = useCallback(() => {
    const items = multiRef.current;
    if (items.length === 0) return;
    const ids = new Set(items.map((i) => `${i.kind}:${i.id}`));
    setTemplate((t) => {
      const strip = (region: "headerBox" | "footerBox", b: BoxElement): BoxElement => {
        if (!ids.has(`${region}:${b.id}`) || !b.groupId) return b;
        const { groupId: _g, ...rest } = b as BoxElement & { groupId?: string };
        return rest as BoxElement;
      };
      return {
        ...t,
        header: t.header.map((b) => strip("headerBox", b)),
        footer: t.footer.map((b) => strip("footerBox", b)),
      };
    });
  }, [setTemplate]);


  const getSelectedBoxes = useCallback(() => {
    const items = multiRef.current;
    const t = templateRef.current;
    return items
      .map((it) => {
        const region: Region = it.kind === "headerBox" ? "header" : "footer";
        const list = region === "header" ? t.header : t.footer;
        const box = list.find((b) => b.id === it.id);
        return box ? { region, box } : null;
      })
      .filter((x): x is { region: Region; box: BoxElement } => x !== null);
  }, []);

  const alignSelected = useCallback(
    (m: "left" | "right" | "center" | "top" | "bottom" | "middle") => {
      const sel = getSelectedBoxes();
      if (sel.length < 2) return;
      const boxes = sel.map((s) => s.box);
      const minX = Math.min(...boxes.map((b) => b.x));
      const maxX = Math.max(...boxes.map((b) => b.x + b.width));
      const minY = Math.min(...boxes.map((b) => b.y));
      const maxY = Math.max(...boxes.map((b) => b.y + b.height));
      const cx = (minX + maxX) / 2;
      const cy = (minY + maxY) / 2;
      mapSelected((_r, b) => {
        switch (m) {
          case "left":
            return { ...b, x: minX };
          case "right":
            return { ...b, x: maxX - b.width };
          case "center":
            return { ...b, x: cx - b.width / 2 };
          case "top":
            return { ...b, y: minY };
          case "bottom":
            return { ...b, y: maxY - b.height };
          case "middle":
            return { ...b, y: cy - b.height / 2 };
        }
      });
    },
    [getSelectedBoxes, mapSelected],
  );

  const distributeSelected = useCallback(
    (axis: "h" | "v") => {
      const sel = getSelectedBoxes();
      if (sel.length < 3) return;
      const boxes = [...sel.map((s) => s.box)];
      boxes.sort((a, b) => (axis === "h" ? a.x - b.x : a.y - b.y));
      const first = boxes[0];
      const last = boxes[boxes.length - 1];
      const span =
        axis === "h" ? last.x + last.width - first.x : last.y + last.height - first.y;
      const totalSize = boxes.reduce(
        (acc, b) => acc + (axis === "h" ? b.width : b.height),
        0,
      );
      const gap = (span - totalSize) / (boxes.length - 1);
      let cursor = axis === "h" ? first.x : first.y;
      const posMap = new Map<string, number>();
      for (const b of boxes) {
        posMap.set(b.id, cursor);
        cursor += (axis === "h" ? b.width : b.height) + gap;
      }
      mapSelected((_r, b) => {
        const p = posMap.get(b.id);
        if (p === undefined) return b;
        return axis === "h" ? { ...b, x: p } : { ...b, y: p };
      });
    },
    [getSelectedBoxes, mapSelected],
  );


  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inEditable =
        !!target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable);
      const mod = e.ctrlKey || e.metaKey;
      const key = e.key;
      const lower = key.toLowerCase();

      // Undo/Redo (only when not typing into a field)
      if (mod && !inEditable && lower === "z" && !e.shiftKey) {
        e.preventDefault();
        undo();
        return;
      }
      if (mod && !inEditable && (lower === "y" || (lower === "z" && e.shiftKey))) {
        e.preventDefault();
        redo();
        return;
      }

      // Object clipboard shortcuts — only when an object is selected and not typing
      if (!inEditable && selectionRef.current) {
        if (mod && lower === "c") {
          e.preventDefault();
          copySelection();
          return;
        }
        if (mod && lower === "x") {
          e.preventDefault();
          cutSelection();
          return;
        }
        if (mod && lower === "v") {
          e.preventDefault();
          pasteClipboard();
          return;
        }
        if (mod && lower === "d") {
          e.preventDefault();
          duplicateSelected();
          return;
        }
        if (mod && lower === "g" && !e.shiftKey) {
          e.preventDefault();
          groupSelected();
          return;
        }
        if (mod && lower === "g" && e.shiftKey) {
          e.preventDefault();
          ungroupSelected();
          return;
        }

        if (key === "Delete" || key === "Backspace") {
          e.preventDefault();
          if (multiRef.current.length > 1) deleteSelected();
          else deleteSelection();
          return;
        }
        if (key === "Escape") {
          e.preventDefault();
          setSelection(null);
          setMultiSelection([]);
          return;
        }
        if (key.startsWith("Arrow")) {
          e.preventDefault();
          const step = e.shiftKey ? 5 : 1;
          const dx = key === "ArrowLeft" ? -step : key === "ArrowRight" ? step : 0;
          const dy = key === "ArrowUp" ? -step : key === "ArrowDown" ? step : 0;
          if (multiRef.current.length > 1) moveSelectedBy(dx, dy);
          else nudgeSelection(dx, dy);
          return;
        }
      }

      if (!inEditable && key === "Escape") {
        setSelection(null);
        setMultiSelection([]);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [
    undo,
    redo,
    copySelection,
    cutSelection,
    pasteClipboard,
    deleteSelection,
    nudgeSelection,
    duplicateSelected,
    deleteSelected,
    moveSelectedBy,
    groupSelected,
    ungroupSelected,
  ]);




  const value = useMemo<Ctx>(
    () => ({
      mode,
      setMode,
      templates,
      template,
      activeTemplateId,
      headerLocked,
      footerLocked,
      setHeaderLocked,
      setFooterLocked,
      selection,
      select,
      multiSelection,
      toggleSelect,
      selectMany,
      isItemSelected,
      clearSelection,
      patchSelected,
      moveSelectedBy,
      duplicateSelected,
      deleteSelected,
      alignSelected,
      distributeSelected,
      groupSelected,
      ungroupSelected,


      documentBody,
      setDocumentBody,
      updateTemplate,
      updatePageSetup,
      updatePageNumber,
      updateSignature,
      updateRegionBackground,
      applyHeaderPreset,
      applyFooterPreset,
      addBox,
      addBoxes,
      updateBox,
      removeBox,
      reorderBox,
      duplicateBox,
      toggleBoxHidden,
      saveCurrentTemplate,
      saveAsTemplate,
      importTemplate,

      loadTemplate,
      newTemplate,
      removeTemplate,
      undo,
      redo,
      canUndo,
      canRedo,
      beginBatch,
      endBatch,
      fontPrefs,
      markFontUsed,
      toggleFavouriteFont,
    }),
    [
      mode,
      templates,
      template,
      activeTemplateId,
      headerLocked,
      footerLocked,
      selection,
      multiSelection,
      select,
      toggleSelect,
      selectMany,
      isItemSelected,
      clearSelection,
      patchSelected,
      moveSelectedBy,
      duplicateSelected,
      deleteSelected,
      alignSelected,
      distributeSelected,
      groupSelected,
      ungroupSelected,

      documentBody,

      setDocumentBody,
      updateTemplate,
      updatePageSetup,
      updatePageNumber,
      updateSignature,
      updateRegionBackground,
      applyHeaderPreset,
      applyFooterPreset,
      addBox,
      addBoxes,
      updateBox,
      removeBox,
      reorderBox,
      duplicateBox,
      toggleBoxHidden,
      saveCurrentTemplate,
      saveAsTemplate,
      importTemplate,

      loadTemplate,
      newTemplate,
      removeTemplate,
      undo,
      redo,
      canUndo,
      canRedo,
      beginBatch,
      endBatch,
      fontPrefs,
      markFontUsed,
      toggleFavouriteFont,
    ],
  );

  return <LetterheadCtx.Provider value={value}>{children}</LetterheadCtx.Provider>;
}

export function useLetterhead() {
  const ctx = useContext(LetterheadCtx);
  if (!ctx) throw new Error("useLetterhead must be used within LetterheadProvider");
  return ctx;
}
