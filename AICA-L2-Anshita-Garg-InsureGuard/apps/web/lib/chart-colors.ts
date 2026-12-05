import type { Accent } from "@/lib/nav";

/** Theme-aware colours for SVG fills and strokes (switch automatically in dark mode). */
export const CHART_COLOR: Record<Accent, string> = {
  teal: "hsl(var(--brand-teal))",
  violet: "hsl(var(--brand-violet))",
  amber: "hsl(var(--brand-amber))",
  coral: "hsl(var(--brand-coral))",
  sky: "hsl(var(--brand-sky))",
};

/** Series order for categorical charts: teal, violet, amber, coral, sky. */
export const SERIES_COLORS = [
  CHART_COLOR.teal,
  CHART_COLOR.violet,
  CHART_COLOR.amber,
  CHART_COLOR.coral,
  CHART_COLOR.sky,
];

/** Neutral for an "Other" bucket. */
export const OTHER_COLOR = "hsl(var(--muted-foreground) / 0.45)";

export const AXIS_TICK = { fill: "hsl(var(--muted-foreground))", fontSize: 12 };
export const GRID_STROKE = "hsl(var(--border))";
