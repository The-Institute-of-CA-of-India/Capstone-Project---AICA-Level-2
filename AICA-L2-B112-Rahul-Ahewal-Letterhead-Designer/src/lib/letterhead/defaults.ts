import type {
  BoxElement,
  FontFamilyKey,
  ImageBox,
  LetterheadTemplate,
  PageNumberSettings,
  PageSetup,
  SignatureSettings,
  TextBox,
} from "./types";
import { HEADER_PRESETS, FOOTER_PRESETS } from "./presets";

export const DEFAULT_PAGE_SETUP: PageSetup = {
  size: "A4",
  orientation: "portrait",
  margins: { top: 20, right: 20, bottom: 20, left: 20 },
  headerHeight: 35,
  footerHeight: 25,
  headerScope: "all",
  footerScope: "all",
};

export const DEFAULT_PAGE_NUMBER: PageNumberSettings = {
  enabled: false,
  scope: "all",
  location: "footer",
  position: "center",
  format: "page-n-of-m",
};

export const DEFAULT_SIGNATURE: SignatureSettings = {
  enabled: false,
  mode: "line",
  label: "Authorized Signatory",
  width: 60,
  height: 20,
};

export const DEFAULT_HEADER_BG: import("./types").RegionBackground = {
  kind: "none",
  color: "#ffffff",
  gradientTo: "#e2e8f0",
  gradientAngle: 90,
  pattern: "dots",
  opacity: 1,
};

export const DEFAULT_FOOTER_BG: import("./types").RegionBackground = {
  kind: "none",
  color: "#f8fafc",
  gradientTo: "#e2e8f0",
  gradientAngle: 90,
  pattern: "dots",
  opacity: 1,
};

export const PAGE_DIMENSIONS: Record<"A4" | "Letter", { w: number; h: number }> = {
  A4: { w: 210, h: 297 },
  Letter: { w: 216, h: 279 },
};

export const FONT_FAMILIES: Record<FontFamilyKey, string> = {
  sans: "ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif",
  serif: "Georgia, 'Times New Roman', Times, serif",
  mono: "ui-monospace, 'SF Mono', Menlo, Consolas, monospace",
  arial: "Arial, Helvetica, sans-serif",
  helvetica: "Helvetica, 'Helvetica Neue', Arial, sans-serif",
  calibri: "Calibri, 'Segoe UI', Candara, sans-serif",
  times: "'Times New Roman', Times, serif",
  cambria: "Cambria, Georgia, serif",
  georgia: "Georgia, 'Times New Roman', serif",
  garamond: "Garamond, 'EB Garamond', 'Times New Roman', serif",
  palatino: "'Palatino Linotype', Palatino, 'Book Antiqua', serif",
  bookman: "'Bookman Old Style', 'Bookman', Georgia, serif",
  verdana: "Verdana, Geneva, sans-serif",
  tahoma: "Tahoma, Geneva, sans-serif",
  trebuchet: "'Trebuchet MS', 'Lucida Grande', sans-serif",
  segoe: "'Segoe UI', Tahoma, sans-serif",
  courier: "'Courier New', Courier, monospace",
  consolas: "Consolas, 'Lucida Console', monospace",
  poppins: "'Poppins', 'Segoe UI', sans-serif",
  inter: "'Inter', 'Segoe UI', sans-serif",
  roboto: "'Roboto', 'Segoe UI', sans-serif",
  opensans: "'Open Sans', 'Segoe UI', sans-serif",
  lato: "'Lato', 'Segoe UI', sans-serif",
  montserrat: "'Montserrat', 'Segoe UI', sans-serif",
  merriweather: "'Merriweather', Georgia, serif",
  playfair: "'Playfair Display', Georgia, serif",
  raleway: "'Raleway', 'Segoe UI', sans-serif",
  nunito: "'Nunito', 'Segoe UI', sans-serif",
  sourcesans: "'Source Sans 3', 'Source Sans Pro', 'Segoe UI', sans-serif",
  ptsans: "'PT Sans', 'Segoe UI', sans-serif",
  ptserif: "'PT Serif', Georgia, serif",
  oswald: "'Oswald', 'Segoe UI', sans-serif",
  notosans: "'Noto Sans', 'Segoe UI', sans-serif",
  notoserif: "'Noto Serif', Georgia, serif",
};

export const FONT_FAMILY_LABELS: Record<FontFamilyKey, string> = {
  sans: "System Sans",
  serif: "System Serif",
  mono: "System Mono",
  arial: "Arial",
  helvetica: "Helvetica",
  calibri: "Calibri",
  times: "Times New Roman",
  cambria: "Cambria",
  georgia: "Georgia",
  garamond: "Garamond",
  palatino: "Palatino",
  bookman: "Bookman",
  verdana: "Verdana",
  tahoma: "Tahoma",
  trebuchet: "Trebuchet MS",
  segoe: "Segoe UI",
  courier: "Courier New",
  consolas: "Consolas",
  poppins: "Poppins",
  inter: "Inter",
  roboto: "Roboto",
  opensans: "Open Sans",
  lato: "Lato",
  montserrat: "Montserrat",
  merriweather: "Merriweather",
  playfair: "Playfair Display",
  raleway: "Raleway",
  nunito: "Nunito",
  sourcesans: "Source Sans 3",
  ptsans: "PT Sans",
  ptserif: "PT Serif",
  oswald: "Oswald",
  notosans: "Noto Sans",
  notoserif: "Noto Serif",
};

export function makeTextBox(overrides: Partial<TextBox> = {}): TextBox {
  return {
    id: crypto.randomUUID(),
    kind: "text",
    x: 10,
    y: 5,
    width: 60,
    height: 12,
    html: "Text",
    fontSize: 11,
    fontFamily: "sans",
    color: "#0f172a",
    bold: false,
    italic: false,
    align: "left",
    ...overrides,
  };
}

export function makeImageBox(src: string, overrides: Partial<ImageBox> = {}): ImageBox {
  return {
    id: crypto.randomUUID(),
    kind: "image",
    x: 5,
    y: 3,
    width: 30,
    height: 20,
    src,
    ...overrides,
  };
}

export function createBlankTemplate(name = "Untitled Template"): LetterheadTemplate {
  // Ship a professionally styled default so newly created documents already
  // look like they were formatted by an experienced professional.
  const defaultHeader =
    HEADER_PRESETS.find((p) => p.id === "h-corporate-blue") ?? HEADER_PRESETS[0];
  const defaultFooter =
    FOOTER_PRESETS.find((p) => p.id === "f-multi-row-balanced") ?? FOOTER_PRESETS[0];
  return {
    id: crypto.randomUUID(),
    name,
    pageSetup: { ...DEFAULT_PAGE_SETUP, margins: { ...DEFAULT_PAGE_SETUP.margins } },
    header: defaultHeader.build(),
    footer: defaultFooter.build(),
    headerPresetId: defaultHeader.id,
    footerPresetId: defaultFooter.id,
    pageNumber: { ...DEFAULT_PAGE_NUMBER },
    signature: { ...DEFAULT_SIGNATURE },
    headerBackground: { ...DEFAULT_HEADER_BG },
    footerBackground: { ...DEFAULT_FOOTER_BG },
    updatedAt: Date.now(),
  };
}

export function formatPageNumber(
  format: PageNumberSettings["format"],
  page: number,
  total: number,
): string {
  switch (format) {
    case "n":
      return String(page);
    case "page-n":
      return `Page ${page}`;
    case "page-n-of-m":
      return `Page ${page} of ${total}`;
  }
}

// Migrate old templates that used HeaderLayout (columns) into free-form boxes.
export function migrateTemplate(t: LetterheadTemplate): LetterheadTemplate {
  const anyT = t as unknown as {
    header: unknown;
    footer: unknown;
  };
  const next: LetterheadTemplate = { ...t };
  if (!Array.isArray(anyT.header)) {
    next.header = HEADER_PRESETS[0].build();
    next.headerPresetId = HEADER_PRESETS[0].id;
  } else {
    // Ensure new TextBox fields exist on old text boxes.
    next.header = (anyT.header as BoxElement[]).map(normalizeBox);
  }
  if (!Array.isArray(anyT.footer)) {
    next.footer = FOOTER_PRESETS[0].build();
    next.footerPresetId = FOOTER_PRESETS[0].id;
  } else {
    next.footer = (anyT.footer as BoxElement[]).map(normalizeBox);
  }
  if (!next.headerBackground) next.headerBackground = { ...DEFAULT_HEADER_BG };
  if (!next.footerBackground) next.footerBackground = { ...DEFAULT_FOOTER_BG };
  return next;
}

function normalizeBox(b: BoxElement): BoxElement {
  if (b.kind === "text") {
    const t = b as Partial<TextBox> & TextBox;
    return {
      ...t,
      fontFamily: t.fontFamily ?? "sans",
      color: t.color ?? "#0f172a",
      bold: t.bold ?? false,
      italic: t.italic ?? false,
    };
  }
  if (b.kind === "decoration") {
    const d = b as Partial<import("./types").DecorationBox> & import("./types").DecorationBox;
    return {
      ...d,
      color: d.color ?? "#0f172a",
      gradientEnabled: d.gradientEnabled ?? false,
      gradientTo: d.gradientTo ?? "#1d4ed8",
      gradientAngle: d.gradientAngle ?? 90,
      thickness: d.thickness ?? 0.6,
      opacity: d.opacity ?? 1,
    };
  }
  return b;
}
