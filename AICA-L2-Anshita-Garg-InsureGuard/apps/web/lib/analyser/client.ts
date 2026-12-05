/**
 * Browser-side calls to the FastAPI AI service at NEXT_PUBLIC_AI_API_URL.
 * Uploads use XMLHttpRequest so the page can show upload progress.
 */

import type { Analysis, Health, SaveInfo } from "./types";

export const AI_API_URL = (process.env.NEXT_PUBLIC_AI_API_URL || "http://localhost:8000").replace(/\/+$/, "");
export const DEFAULT_MAX_MB = 10;
/** Above this, warn that upload and analysis take longer. */
export const LARGE_FILE_BYTES = 5 * 1024 * 1024;

export class AiApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public status = 0,
  ) {
    super(message);
  }
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

/** Client-side check before uploading; the service checks again. Returns an error message or null. */
export function checkPdf(file: File, maxMb = DEFAULT_MAX_MB): string | null {
  const isPdf = file.name.toLowerCase().endsWith(".pdf") && (file.type === "" || file.type === "application/pdf" || file.type === "application/x-pdf");
  if (!isPdf) return `"${file.name}" is not a PDF. Choose a .pdf file.`;
  if (file.size === 0) return `"${file.name}" is empty.`;
  if (file.size > maxMb * 1024 * 1024) return `"${file.name}" is ${formatBytes(file.size)}. The limit is ${maxMb} MB.`;
  return null;
}

function unreachable(): AiApiError {
  return new AiApiError(
    "service_unreachable",
    `Can't reach the AI service at ${AI_API_URL}. Start it (see services/ai-api/README.md) and try again.`,
  );
}

function fromBody(status: number, text: string): AiApiError {
  try {
    const body = JSON.parse(text);
    if (body?.error?.message) return new AiApiError(body.error.code ?? "error", body.error.message, status);
  } catch {
    /* not JSON */
  }
  return new AiApiError("http_error", `The AI service returned an error (HTTP ${status}).`, status);
}

export type UploadOptions = {
  onUploadProgress?: (fraction: number) => void;
  onUploaded?: () => void;
  signal?: AbortSignal;
  timeoutMs?: number;
};

/** POST multipart form data and parse the JSON reply. */
export function postForm<T>(path: string, form: FormData, opts: UploadOptions = {}): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${AI_API_URL}${path}`);
    xhr.responseType = "text";
    xhr.timeout = opts.timeoutMs ?? 10 * 60 * 1000;

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) opts.onUploadProgress?.(e.loaded / e.total);
    };
    xhr.upload.onload = () => opts.onUploaded?.();
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as T);
        } catch {
          reject(new AiApiError("bad_response", "The AI service sent a reply that could not be read.", xhr.status));
        }
      } else {
        reject(fromBody(xhr.status, xhr.responseText));
      }
    };
    xhr.onerror = () => reject(unreachable());
    xhr.ontimeout = () => reject(new AiApiError("timeout", "The AI service took too long to reply. Try again, or try a shorter document."));
    xhr.onabort = () => reject(new AiApiError("cancelled", "Cancelled."));

    if (opts.signal) {
      if (opts.signal.aborted) return xhr.abort();
      opts.signal.addEventListener("abort", () => xhr.abort(), { once: true });
    }
    xhr.send(form);
  });
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  let res: Response;
  try {
    res = await fetch(`${AI_API_URL}/health`, { signal, cache: "no-store" });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw unreachable();
  }
  if (!res.ok) throw fromBody(res.status, await res.text());
  return res.json();
}

/** Save an analysis that came back unsaved, against a chosen policy. No Claude call. */
export async function saveAnalysis(analysis: Analysis, policyId: string): Promise<SaveInfo> {
  let res: Response;
  try {
    res = await fetch(`${AI_API_URL}/save-analysis`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ analysis, policy_id: policyId }),
    });
  } catch {
    throw unreachable();
  }
  const text = await res.text();
  if (!res.ok) throw fromBody(res.status, text);
  return (JSON.parse(text) as { saved: SaveInfo }).saved;
}
