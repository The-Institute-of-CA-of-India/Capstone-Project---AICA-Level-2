export type Vec = { x: number; y: number };
export type Size = { width: number; height: number };

// ---------------- Boxes (free-form for both header & footer) ----------------

export type FontFamilyKey =
  | "sans"
  | "serif"
  | "mono"
  | "arial"
  | "helvetica"
  | "calibri"
  | "times"
  | "cambria"
  | "georgia"
  | "garamond"
  | "palatino"
  | "bookman"
  | "verdana"
  | "tahoma"
  | "trebuchet"
  | "segoe"
  | "courier"
  | "consolas"
  | "poppins"
  | "inter"
  | "roboto"
  | "opensans"
  | "lato"
  | "montserrat"
  | "merriweather"
  | "playfair"
  | "raleway"
  | "nunito"
  | "sourcesans"
  | "ptsans"
  | "ptserif"
  | "oswald"
  | "notosans"
  | "notoserif";

export type TextBox = {
  id: string;
  kind: "text";
  x: number;
  y: number;
  width: number;
  height: number;
  html: string;
  fontSize: number;
  fontFamily: FontFamilyKey;
  color: string;
  bold: boolean;
  italic: boolean;
  align: "left" | "center" | "right";
  hidden?: boolean;
  groupId?: string;
};

export type ImageBox = {
  id: string;
  kind: "image";
  x: number;
  y: number;
  width: number;
  height: number;
  src: string;
  hidden?: boolean;
  groupId?: string;
};

export type DecorationStyle =
  | "single"
  | "double"
  | "strip"
  | "gold"
  | "minimal"
  | "wave";

export type DecorationBox = {
  id: string;
  kind: "decoration";
  x: number;
  y: number;
  width: number;
  height: number;
  style: DecorationStyle;
  color: string;
  gradientEnabled: boolean;
  gradientTo: string;
  gradientAngle: number; // 0..360
  thickness: number; // mm
  opacity: number; // 0..1
  hidden?: boolean;
  groupId?: string;
};

export type BoxElement = TextBox | ImageBox | DecorationBox;

// ---------------- Page / template ----------------------------

export type PageSize = "A4" | "Letter";
export type Orientation = "portrait" | "landscape";

export type RegionScope = "all" | "firstOnly" | "exceptFirst";

export type PageSetup = {
  size: PageSize;
  orientation: Orientation;
  margins: { top: number; right: number; bottom: number; left: number };
  headerHeight: number;
  footerHeight: number;
  headerScope?: RegionScope;
  footerScope?: RegionScope;
};

export type PageNumberScope = "all" | "firstOnly" | "exceptFirst";
export type PageNumberPosition = "left" | "center" | "right";
export type PageNumberLocation = "header" | "footer";
export type PageNumberFormat = "n" | "page-n" | "page-n-of-m";

export type PageNumberSettings = {
  enabled: boolean;
  scope: PageNumberScope;
  location: PageNumberLocation;
  position: PageNumberPosition;
  format: PageNumberFormat;
};

export type SignatureSettings = {
  enabled: boolean;
  mode: "image" | "line";
  imageSrc?: string;
  label: string;
  width: number;
  height: number;
};

export type BackgroundKind = "none" | "solid" | "gradient" | "pattern" | "image";
export type PatternKind = "dots" | "grid" | "stripes" | "diag";

export type RegionBackground = {
  kind: BackgroundKind;
  color: string; // solid or gradient stop A / pattern fg
  gradientTo: string; // gradient stop B
  gradientAngle: number; // 0-360
  pattern: PatternKind;
  imageSrc?: string;
  opacity: number; // 0-1
};

export type LetterheadTemplate = {
  id: string;
  name: string;
  pageSetup: PageSetup;
  header: BoxElement[];
  footer: BoxElement[];
  headerPresetId?: string;
  footerPresetId?: string;
  headerBackground: RegionBackground;
  footerBackground: RegionBackground;
  pageNumber: PageNumberSettings;
  signature: SignatureSettings;
  updatedAt: number;
};

export type AppMode = "designer" | "editor";

export type Region = "header" | "footer";

export type Selection =
  | { kind: "headerBox"; id: string }
  | { kind: "footerBox"; id: string }
  | null;

export type SelectionItem = { kind: "headerBox" | "footerBox"; id: string };

