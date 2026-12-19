import type { Attachment } from "@/types";

export const MAX_ATTACHMENT_MB = 10;
export const ATTACH_ACCEPT = "image/*,application/pdf,.doc,.docx,.xls,.xlsx,.txt";

/** Small JPEG thumbnail (≤360 px) so the receipt can keep a preview without filling browser storage. */
async function thumbnail(file: File): Promise<string | undefined> {
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, 360 / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * scale); c.height = Math.round(bmp.height * scale);
    c.getContext("2d")?.drawImage(bmp, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.6);
  } catch { return undefined; }
}

export async function readAttachment(file: File): Promise<Attachment> {
  if (file.size > MAX_ATTACHMENT_MB * 1024 * 1024) throw new Error(`File is larger than ${MAX_ATTACHMENT_MB} MB.`);
  const isImage = file.type.startsWith("image/");
  const thumb = isImage ? await thumbnail(file) : undefined;
  return { name: file.name, type: file.type || "application/octet-stream", size: file.size, url: URL.createObjectURL(file), ...(thumb ? { thumb } : {}) };
}

/** What is kept in storage: no session-only object URL. */
export function persistable(a: Attachment): Attachment {
  const { url: _url, ...rest } = a;
  return rest;
}

export const formatSize = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);
