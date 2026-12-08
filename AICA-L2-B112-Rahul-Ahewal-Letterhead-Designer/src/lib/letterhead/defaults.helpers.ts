// Split-out helpers to avoid a circular import between defaults.ts and presets.ts.
import type { DecorationBox, DecorationStyle, ImageBox, TextBox } from "./types";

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

export function makeDecorationBox(
  style: DecorationStyle,
  overrides: Partial<DecorationBox> = {},
): DecorationBox {
  return {
    id: crypto.randomUUID(),
    kind: "decoration",
    x: 0,
    y: 0,
    width: 170,
    height: 3,
    style,
    color: "#0f172a",
    gradientEnabled: false,
    gradientTo: "#1d4ed8",
    gradientAngle: 90,
    thickness: 0.6,
    opacity: 1,
    ...overrides,
  };
}

/**
 * Vector-based decoration renderer. Returns an inline SVG string that scales
 * cleanly to fill its container (px, mm, or print). preserveAspectRatio=none
 * lets horizontal dividers stretch to any width without distortion of the
 * stroke thickness (thickness is controlled in viewBox units).
 */
export function buildDecorationSvg(box: DecorationBox): string {
  const W = 100;
  const H = 10;
  const bh = Math.max(0.01, box.height);
  // Map user's mm-based thickness into viewBox units (H = box.height mm).
  const t = Math.max(0.1, Math.min(H, (box.thickness / bh) * H));
  const opacity = Math.max(0, Math.min(1, box.opacity ?? 1));
  const gid = `dg-${box.id.replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const paint = box.gradientEnabled ? `url(#${gid})` : box.color;
  const gradient = box.gradientEnabled
    ? `<defs><linearGradient id="${gid}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="${W}" y2="0" gradientTransform="rotate(${box.gradientAngle} ${W / 2} ${H / 2})"><stop offset="0%" stop-color="${box.color}"/><stop offset="100%" stop-color="${box.gradientTo}"/></linearGradient></defs>`
    : "";

  const cy = H / 2;
  let shape = "";
  switch (box.style) {
    case "single":
      shape = `<line x1="0" y1="${cy}" x2="${W}" y2="${cy}" stroke="${paint}" stroke-width="${t}" vector-effect="non-scaling-stroke"/>`;
      break;
    case "double": {
      const gap = Math.min(cy - 0.1, t * 1.6);
      shape =
        `<line x1="0" y1="${cy - gap}" x2="${W}" y2="${cy - gap}" stroke="${paint}" stroke-width="${t}"/>` +
        `<line x1="0" y1="${cy + gap}" x2="${W}" y2="${cy + gap}" stroke="${paint}" stroke-width="${t * 0.6}"/>`;
      break;
    }
    case "gold": {
      const gap = Math.min(cy - 0.1, t * 1.4);
      shape =
        `<line x1="0" y1="${cy - gap * 0.5}" x2="${W}" y2="${cy - gap * 0.5}" stroke="${paint}" stroke-width="${t}"/>` +
        `<line x1="0" y1="${cy + gap * 0.5}" x2="${W}" y2="${cy + gap * 0.5}" stroke="${paint}" stroke-width="${t * 0.5}" opacity="0.7"/>`;
      break;
    }
    case "minimal":
      shape = `<line x1="0" y1="${cy}" x2="${W}" y2="${cy}" stroke="${paint}" stroke-width="${t * 0.5}"/>`;
      break;
    case "strip":
      shape = `<rect x="0" y="0" width="${W}" height="${H}" fill="${paint}"/>`;
      break;
    case "wave": {
      const amp = Math.min(cy - 0.2, Math.max(0.4, t * 1.5));
      const step = 10;
      let d = `M 0 ${cy}`;
      let up = true;
      for (let x = 0; x < W; x += step) {
        const midX = x + step / 2;
        const midY = cy + (up ? -amp : amp);
        d += ` Q ${midX} ${midY} ${x + step} ${cy}`;
        up = !up;
      }
      shape = `<path d="${d}" fill="none" stroke="${paint}" stroke-width="${t}" stroke-linecap="round"/>`;
      break;
    }
  }

  return `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="display:block;opacity:${opacity};overflow:visible">${gradient}${shape}</svg>`;
}

export function decorationSvgDataUri(box: DecorationBox): string {
  return "data:image/svg+xml;utf8," + encodeURIComponent(buildDecorationSvg(box));
}
