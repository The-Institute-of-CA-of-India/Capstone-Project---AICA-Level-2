import type { FontFamilyKey, LetterheadTemplate } from "./types";
import { migrateTemplate } from "./defaults";

const TEMPLATES_KEY = "ld:templates";
const ACTIVE_KEY = "ld:activeTemplateId";
const DOC_KEY = "ld:documentBody";
const FONT_PREFS_KEY = "ld:fontPrefs";
const RIGHT_SIDEBAR_KEY = "ld:rightSidebarCollapsed";

function safeGet<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function safeSet(key: string, value: unknown) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    window.alert(
      "Could not save — browser storage is full. Try using smaller logo/images (under ~500 KB) and save again.",
    );
  }
}

export function loadTemplates(): LetterheadTemplate[] {
  return safeGet<LetterheadTemplate[]>(TEMPLATES_KEY, []).map(migrateTemplate);
}

export function saveTemplates(list: LetterheadTemplate[]) {
  safeSet(TEMPLATES_KEY, list);
}

export function upsertTemplate(tpl: LetterheadTemplate) {
  const list = loadTemplates();
  const idx = list.findIndex((t) => t.id === tpl.id);
  const next = { ...tpl, updatedAt: Date.now() };
  if (idx >= 0) list[idx] = next;
  else list.push(next);
  saveTemplates(list);
  return next;
}

export function deleteTemplate(id: string) {
  saveTemplates(loadTemplates().filter((t) => t.id !== id));
  if (loadActiveTemplateId() === id) setActiveTemplateId(null);
}

export function loadActiveTemplateId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ACTIVE_KEY);
}

export function setActiveTemplateId(id: string | null) {
  if (typeof window === "undefined") return;
  if (id) window.localStorage.setItem(ACTIVE_KEY, id);
  else window.localStorage.removeItem(ACTIVE_KEY);
}

export function loadDocumentBody(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(DOC_KEY) ?? "";
}

export function saveDocumentBody(html: string) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(DOC_KEY, html);
  } catch {
    /* storage full — keep editing in memory */
  }
}

export type FontPrefs = { recent: FontFamilyKey[]; favourites: FontFamilyKey[] };

export function loadFontPrefs(): FontPrefs {
  return safeGet<FontPrefs>(FONT_PREFS_KEY, { recent: [], favourites: [] });
}

export function saveFontPrefs(prefs: FontPrefs) {
  safeSet(FONT_PREFS_KEY, prefs);
}

export function loadRightSidebarCollapsed(): boolean {
  return safeGet<boolean>(RIGHT_SIDEBAR_KEY, false);
}

export function saveRightSidebarCollapsed(v: boolean) {
  safeSet(RIGHT_SIDEBAR_KEY, v);
}

const SECTION_OPEN_KEY = "ld:sectionOpen";

export function loadSectionOpen(id: string, fallback: boolean): boolean {
  const map = safeGet<Record<string, boolean>>(SECTION_OPEN_KEY, {});
  return typeof map[id] === "boolean" ? map[id] : fallback;
}

export function saveSectionOpen(id: string, open: boolean) {
  const map = safeGet<Record<string, boolean>>(SECTION_OPEN_KEY, {});
  map[id] = open;
  safeSet(SECTION_OPEN_KEY, map);
}

