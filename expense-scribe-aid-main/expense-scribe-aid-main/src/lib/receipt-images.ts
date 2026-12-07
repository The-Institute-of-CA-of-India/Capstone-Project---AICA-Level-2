import { supabase } from "@/integrations/supabase/client";
import type { Expense } from "./types";
import type { Invoice } from "./claim-pdf";

async function blobToDataUrl(blob: Blob) {
  return await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Could not read receipt image"));
    reader.readAsDataURL(blob);
  });
}

/** Whole PDF should stay under ~3.5 MB; leave room for the summary pages. */
const TOTAL_IMAGE_BUDGET = 3.2 * 1024 * 1024;
const MAX_SIDE = 1800; // plenty for readable print on A4
const MIN_SIDE = 1100; // never shrink below this so text stays readable

function dataUrlBytes(url: string) {
  const i = url.indexOf(",");
  return Math.floor(((url.length - i - 1) * 3) / 4);
}

/**
 * Upright (EXIF + portrait), resized and JPEG-compressed to fit a byte budget
 * while keeping text crisp.
 */
async function normalizeOrientation(
  blob: Blob,
  budget: number,
): Promise<{ dataUrl: string; format: "JPEG" | "PNG" } | null> {
  if (typeof createImageBitmap !== "function" || typeof document === "undefined") return null;
  try {
    const bitmap = await createImageBitmap(blob, { imageOrientation: "from-image" });
    const rotate = bitmap.width > bitmap.height;
    const srcW = rotate ? bitmap.height : bitmap.width;
    const srcH = rotate ? bitmap.width : bitmap.height;
    const render = (maxSide: number, quality: number) => {
      const scale = Math.min(1, maxSide / Math.max(srcW, srcH));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(srcW * scale);
      canvas.height = Math.round(srcH * scale);
      const ctx = canvas.getContext("2d")!;
      ctx.imageSmoothingQuality = "high";
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale);
      if (rotate) {
        ctx.translate(srcW, 0);
        ctx.rotate(Math.PI / 2);
      }
      ctx.drawImage(bitmap, 0, 0);
      return canvas.toDataURL("image/jpeg", quality);
    };
    const steps: [number, number][] = [
      [MAX_SIDE, 0.82], [MAX_SIDE, 0.74], [1500, 0.74], [1500, 0.66], [1300, 0.66], [MIN_SIDE, 0.62], [MIN_SIDE, 0.55],
    ];
    let dataUrl = "";
    for (const [side, q] of steps) {
      dataUrl = render(side, q);
      if (dataUrlBytes(dataUrl) <= budget) break;
    }
    bitmap.close?.();
    return { dataUrl, format: "JPEG" };
  } catch {
    return null;
  }
}

export async function fetchInvoices(expenses: Expense[]): Promise<Invoice[]> {
  const out: Invoice[] = [];
  const withFiles = expenses.filter((e) => e.receipt_path);
  let remaining = TOTAL_IMAGE_BUDGET;
  for (let i = 0; i < withFiles.length; i++) {
    const expense = withFiles[i]!;
    const { data, error } = await supabase.storage.from("receipts").download(expense.receipt_path!);
    if (error || !data) continue;
    const budget = Math.max(60 * 1024, remaining / (withFiles.length - i));
    try {
      const fixed = await normalizeOrientation(data, budget);
      const dataUrl = fixed?.dataUrl ?? (await blobToDataUrl(data));
      remaining -= dataUrlBytes(dataUrl);
      out.push({
        expense,
        dataUrl,
        format: fixed?.format ?? (dataUrl.startsWith("data:image/png") ? "PNG" : "JPEG"),
      });
    } catch {
      /* skip unreadable receipt */
    }
  }
  return out;
}
