import { SERIES_COLORS } from "@/lib/chart-colors";

/**
 * Up to 15 distinguishable class styles from the 5-colour palette:
 * hue cycles first (teal, violet, amber, coral, sky), then a tier changes
 * bar opacity and line dash. Index comes from the class's position in the
 * full class list, so a class keeps its look when others are filtered out.
 */
const OPACITY = [1, 0.6, 0.35];
const DASH = ["", "6 3", "2 3"];

export type ClassStyle = { color: string; opacity: number; dash: string };

export function classStyle(index: number): ClassStyle {
  const tier = Math.floor(index / SERIES_COLORS.length) % OPACITY.length;
  return {
    color: SERIES_COLORS[index % SERIES_COLORS.length],
    opacity: OPACITY[tier],
    dash: DASH[tier],
  };
}
