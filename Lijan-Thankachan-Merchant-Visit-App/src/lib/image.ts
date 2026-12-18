/**
 * Resize a camera photo and burn a proof stamp (date/time, branch, GPS) into it.
 * The stamp cannot be removed later, so photos double as visit evidence.
 */
export async function processPhoto(file: File, stampLines: string[], maxSide = 1600): Promise<Blob> {
  const bitmap = await loadBitmap(file);
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const w = Math.round(bitmap.width * scale), h = Math.round(bitmap.height * scale);

  const canvas = document.createElement("canvas");
  canvas.width = w; canvas.height = h;
  const ctx = canvas.getContext("2d")!;
  ctx.drawImage(bitmap as CanvasImageSource, 0, 0, w, h);

  const fs = Math.max(14, Math.round(w / 45));
  const pad = Math.round(fs * 0.6);
  const barH = stampLines.length * (fs + 6) + pad * 2;
  ctx.fillStyle = "rgba(0,0,0,0.55)";
  ctx.fillRect(0, h - barH, w, barH);
  ctx.fillStyle = "#fff";
  ctx.font = `600 ${fs}px system-ui, -apple-system, "Segoe UI", Tahoma, sans-serif`;
  ctx.textBaseline = "top";
  stampLines.forEach((line, i) => ctx.fillText(line, pad, h - barH + pad + i * (fs + 6)));

  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("encode failed"))), "image/jpeg", 0.8),
  );
}

async function loadBitmap(file: File): Promise<ImageBitmap | HTMLImageElement> {
  if ("createImageBitmap" in window) {
    try { return await createImageBitmap(file, { imageOrientation: "from-image" } as ImageBitmapOptions); } catch {}
  }
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}
