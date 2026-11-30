import { GoogleGenAI, ThinkingLevel } from '@google/genai';

const DEFAULT_GEMINI_MODEL = 'gemini-4-hydrogen';
const VALID_GEMINI_MODEL_PATTERN = /^(?:models\/)?gemini-[a-z0-9][a-z0-9._-]{1,63}$/i;

export type QuotaScope = 'temporary' | 'daily_or_zero' | 'unspecified';

export interface ParsedGeminiErrorInfo {
  code: string;
  httpStatus: number | null;
  retryable: boolean;
  retryAfterMs: number | null;
  quotaScope: QuotaScope | null;
  pauseQueue: boolean;
  message: string;
}

export class GeminiScreeningError extends Error {
  code: string;
  retryable: boolean;
  httpStatus: number | null;
  retryAfterMs: number | null;
  resumeAt: string | null;
  quotaScope: QuotaScope | null;
  pauseQueue: boolean;

  constructor(
    message: string,
    code: string = 'GEMINI_ERROR',
    retryable: boolean = true,
    opts?: {
      httpStatus?: number | null;
      retryAfterMs?: number | null;
      resumeAt?: string | null;
      quotaScope?: QuotaScope | null;
      pauseQueue?: boolean;
    }
  ) {
    super(message);
    this.name = 'GeminiScreeningError';
    this.code = code;
    this.retryable = retryable;
    this.httpStatus = opts?.httpStatus ?? null;
    this.retryAfterMs = opts?.retryAfterMs ?? null;
    this.resumeAt = opts?.resumeAt ?? null;
    this.quotaScope = opts?.quotaScope ?? null;
    this.pauseQueue = opts?.pauseQueue ?? false;
  }
}

export function isConfiguredGeminiModelValid(): boolean {
  const raw = process.env.GEMINI_MODEL?.trim();
  if (!raw) return true;
  return VALID_GEMINI_MODEL_PATTERN.test(raw);
}

export function getConfiguredGeminiModel(): string {
  const raw = process.env.GEMINI_MODEL?.trim();
  if (raw && VALID_GEMINI_MODEL_PATTERN.test(raw)) {
    return raw.replace(/^models\//i, '');
  }
  return DEFAULT_GEMINI_MODEL;
}

export function redactSecrets(input: string): string {
  return input
    .replace(/AIza[0-9A-Za-z\-_]{20,}/g, '[REDACTED]')
    .replace(/AQ\.[0-9A-Za-z\-_.]{16,}/g, '[REDACTED]')
    .replace(/(?:api[_-]?key|x-goog-api-key)\s*[:=]\s*[^\s"']+/gi, '[REDACTED]');
}

// --- Retry-After & Structured Google RPC Error Parsing ---

function parseDurationToMs(raw: unknown): number | null {
  if (typeof raw === 'number' && Number.isFinite(raw) && raw > 0) {
    return Math.ceil(raw * 1000);
  }
  if (typeof raw !== 'string') return null;
  const trimmed = raw.trim();
  // Google protobuf Duration format: "60s", "59.4s", "120.5s"
  const secMatch = trimmed.match(/^(\d+(?:\.\d+)?)\s*s(?:ec(?:onds?)?)?$/i);
  if (secMatch) {
    const val = parseFloat(secMatch[1]);
    if (Number.isFinite(val) && val > 0) return Math.ceil(val * 1000);
  }
  // Plain integer seconds (HTTP Retry-After header)
  if (/^\d+(?:\.\d+)?$/.test(trimmed)) {
    const val = parseFloat(trimmed);
    if (Number.isFinite(val) && val > 0) return Math.ceil(val * 1000);
  }
  // HTTP-date Retry-After header
  const dateMs = Date.parse(trimmed);
  if (!Number.isNaN(dateMs)) {
    const delta = dateMs - Date.now();
    if (delta > 0) return delta;
  }
  return null;
}

function extractRetryAfterHeaderMs(err: any): number | null {
  const candidates = [
    err?.headers,
    err?.response?.headers,
    err?.error?.headers,
  ];
  for (const h of candidates) {
    if (!h) continue;
    let rawVal: string | null = null;
    if (typeof h.get === 'function') {
      rawVal = h.get('retry-after') || h.get('Retry-After');
    } else if (typeof h === 'object') {
      rawVal = h['retry-after'] || h['Retry-After'] || null;
    }
    if (rawVal) {
      const ms = parseDurationToMs(rawVal);
      if (ms !== null) return ms;
    }
  }
  return null;
}

function tryExtractStructuredBody(err: any): any | null {
  if (err?.details && Array.isArray(err.details)) return err;
  if (err?.error && typeof err.error === 'object') return err.error;
  if (err?.body && typeof err.body === 'object') return err.body?.error || err.body;
  const msg = typeof err?.message === 'string' ? err.message : '';
  const jsonStart = msg.indexOf('{');
  if (jsonStart >= 0) {
    try {
      const parsed = JSON.parse(msg.slice(jsonStart));
      return parsed?.error || parsed;
    } catch {
      // ignore non-JSON suffix
    }
  }
  return null;
}

export function classifyGeminiError(err: any, model: string): GeminiScreeningError {
  if (err instanceof GeminiScreeningError) return err;

  const rawMsg = redactSecrets(String(err?.message || err || 'Unknown Gemini API error'));
  const structured = tryExtractStructuredBody(err);
  const details: any[] = Array.isArray(structured?.details) ? structured.details : [];

  const httpStatus: number | null =
    typeof err?.status === 'number'
      ? err.status
      : typeof err?.code === 'number'
      ? err.code
      : typeof structured?.code === 'number'
      ? structured.code
      : rawMsg.includes('429')
      ? 429
      : rawMsg.includes('503')
      ? 503
      : rawMsg.includes('401')
      ? 401
      : rawMsg.includes('403')
      ? 403
      : rawMsg.includes('404')
      ? 404
      : rawMsg.includes('400')
      ? 400
      : null;

  // Parse Retry-After header + structured RetryInfo + text delay hints
  let retryAfterMs: number | null = extractRetryAfterHeaderMs(err);

  for (const d of details) {
    if (!d || typeof d !== 'object') continue;
    const typeStr = String(d['@type'] || '');
    if (typeStr.includes('RetryInfo') || d.retryDelay !== undefined) {
      const parsedDelay = parseDurationToMs(d.retryDelay);
      if (parsedDelay !== null) {
        retryAfterMs = retryAfterMs !== null ? Math.max(retryAfterMs, parsedDelay) : parsedDelay;
      }
    }
  }

  if (retryAfterMs === null) {
    const textRetryMatch = rawMsg.match(/(?:please\s+)?retry\s+(?:in|after)\s+(\d+(?:\.\d+)?)\s*(?:s|sec|seconds?)/i);
    if (textRetryMatch) {
      const parsed = parseDurationToMs(`${textRetryMatch[1]}s`);
      if (parsed !== null) retryAfterMs = parsed;
    }
  }

  // Parse QuotaFailure details
  const quotaViolations: any[] = [];
  for (const d of details) {
    if (!d || typeof d !== 'object') continue;
    const typeStr = String(d['@type'] || '');
    if (typeStr.includes('QuotaFailure') && Array.isArray(d.violations)) {
      quotaViolations.push(...d.violations);
    }
  }

  const combinedQuotaText = [
    rawMsg,
    structured?.message || '',
    ...quotaViolations.map((v) => JSON.stringify(v)),
  ].join(' ');

  if (
    err?.name === 'AbortError' ||
    rawMsg.toLowerCase().includes('timed out') ||
    rawMsg.toLowerCase().includes('aborted')
  ) {
    return new GeminiScreeningError(
      `Gemini request timed out while querying "${model}" and was cancelled. Click Retry to run this candidate again.`,
      'TIMEOUT',
      true,
      { httpStatus: httpStatus ?? 504 }
    );
  }

  if (
    rawMsg.includes('API_KEY_INVALID') ||
    rawMsg.includes('API key not valid') ||
    httpStatus === 401
  ) {
    return new GeminiScreeningError(
      'Gemini API key is invalid. Check GEMINI_API_KEY in AI Studio Settings > Secrets.',
      'API_KEY_INVALID',
      false,
      { httpStatus: 401 }
    );
  }

  if (rawMsg.includes('PERMISSION_DENIED') || httpStatus === 403) {
    return new GeminiScreeningError(
      'Gemini API permission denied (403). Check your GEMINI_API_KEY permissions and Google Cloud project settings.',
      'PERMISSION_DENIED',
      false,
      { httpStatus: 403 }
    );
  }

  // HTTP 429 / RESOURCE_EXHAUSTED classification
  if (httpStatus === 429 || rawMsg.includes('RESOURCE_EXHAUSTED') || structured?.status === 'RESOURCE_EXHAUSTED') {
    const isZeroAllocation =
      /\blimit\s*[:=]\s*0\b/i.test(combinedQuotaText) ||
      /\bquota_limit_value["']?\s*[:=]\s*["']?0\b/i.test(combinedQuotaText) ||
      quotaViolations.some((v) => String(v?.quotaValue ?? v?.limit ?? '') === '0');

    const isDailyQuota =
      /\b(PerDay|RequestsPerDay|TokensPerDay|per\s+day|daily\s+quota|daily\s+limit|RPD)\b/i.test(combinedQuotaText);

    const isTemporaryRateLimit =
      !isZeroAllocation &&
      !isDailyQuota &&
      (retryAfterMs !== null ||
        /\b(PerMinute|RequestsPerMinute|TokensPerMinute|per\s+minute|RPM|TPM|rate\s+limit)\b/i.test(combinedQuotaText));

    if (isZeroAllocation || isDailyQuota) {
      const reasonDetail = isZeroAllocation
        ? 'Your Google Cloud / AI Studio project currently shows a zero quota allocation (limit: 0) for this model.'
        : 'Your daily Gemini API quota (requests or tokens per day) has been exhausted.';
      return new GeminiScreeningError(
        `${reasonDetail} Automatic retries have been stopped. Check billing status, daily quota limits, and model availability for "${model}" in your Google AI Studio / Google Cloud project, or switch GEMINI_MODEL in Settings > Secrets.`,
        'QUOTA_DAILY_OR_ZERO',
        false,
        {
          httpStatus: 429,
          retryAfterMs,
          quotaScope: 'daily_or_zero',
          pauseQueue: true,
        }
      );
    }

    if (isTemporaryRateLimit) {
      const effectiveWaitMs = retryAfterMs ?? 60_000;
      const secs = Math.ceil(effectiveWaitMs / 1000);
      const resumeAt = new Date(Date.now() + effectiveWaitMs).toISOString();
      return new GeminiScreeningError(
        `Gemini temporary rate limit reached (429). Provider requested waiting at least ${secs}s before retrying (can resume at ${new Date(resumeAt).toLocaleTimeString()}).`,
        'QUOTA_TEMPORARY',
        true,
        {
          httpStatus: 429,
          retryAfterMs: effectiveWaitMs,
          resumeAt,
          quotaScope: 'temporary',
          pauseQueue: true,
        }
      );
    }

    // Google returned 429 without identifying the specific limit or retry delay
    const fallbackWaitMs = retryAfterMs ?? 30_000;
    const resumeAt = new Date(Date.now() + fallbackWaitMs).toISOString();
    return new GeminiScreeningError(
      `Gemini returned HTTP 429 (quota or rate limit exceeded), and Google did not identify whether this is a per-minute or daily limit. Check quota and billing in your Google Cloud / AI Studio project, or retry after ${Math.ceil(fallbackWaitMs / 1000)}s.`,
      'QUOTA_UNSPECIFIED',
      true,
      {
        httpStatus: 429,
        retryAfterMs: fallbackWaitMs,
        resumeAt,
        quotaScope: 'unspecified',
        pauseQueue: true,
      }
    );
  }

  if (
    httpStatus === 503 ||
    rawMsg.includes('UNAVAILABLE') ||
    rawMsg.toLowerCase().includes('high demand')
  ) {
    return new GeminiScreeningError(
      `Gemini model "${model}" is temporarily experiencing high demand (503). Wait briefly and click Retry.`,
      'MODEL_OVERLOADED',
      true,
      { httpStatus: 503, retryAfterMs }
    );
  }

  if (httpStatus === 404 || rawMsg.includes('NOT_FOUND')) {
    return new GeminiScreeningError(
      `Configured Gemini model "${model}" was not found or is unavailable (404). Update GEMINI_MODEL to a supported model (default: gemini-4-hydrogen).`,
      'MODEL_UNAVAILABLE',
      false,
      { httpStatus: 404 }
    );
  }

  if (httpStatus === 400 || rawMsg.includes('INVALID_ARGUMENT')) {
    return new GeminiScreeningError(
      `Gemini rejected the request (400): ${rawMsg.slice(0, 180)}`,
      'INVALID_ARGUMENT',
      false,
      { httpStatus: 400 }
    );
  }

  return new GeminiScreeningError(
    `Gemini API error: ${rawMsg.slice(0, 220)}`,
    'UPSTREAM_ERROR',
    true,
    { httpStatus, retryAfterMs }
  );
}

// --- Shared Server-Side Pacing, Concurrency Limit, Cooldown & Test Hooks ---

export type GeminiTransportFn = (request: {
  model: string;
  contents: any;
  config: Record<string, any>;
  signal: AbortSignal;
}) => Promise<{ text?: string }>;

interface PacerState {
  maxConcurrency: number;
  inFlight: number;
  waitQueue: Array<() => void>;
  cooldownUntilMs: number;
  dailyQuotaBlockedUntilMs: number;
  dailyQuotaMessage: string | null;
  customTransport: GeminiTransportFn | null;
  sleepImpl: (ms: number, signal?: AbortSignal) => Promise<void>;
  nowImpl: () => number;
}

function defaultSleep(ms: number, signal?: AbortSignal): Promise<void> {
  if (ms <= 0) return Promise.resolve();
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    const timer = setTimeout(() => {
      cleanup();
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      cleanup();
      reject(new DOMException('Aborted', 'AbortError'));
    };
    const cleanup = () => {
      signal?.removeEventListener('abort', onAbort);
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

function parseEnvConcurrency(): number {
  const raw = Number(process.env.GEMINI_MAX_CONCURRENCY);
  if (Number.isInteger(raw) && raw >= 1 && raw <= 10) return raw;
  return 1; // Default to ONE in-flight Gemini call across all routes
}

const pacer: PacerState = {
  maxConcurrency: parseEnvConcurrency(),
  inFlight: 0,
  waitQueue: [],
  cooldownUntilMs: 0,
  dailyQuotaBlockedUntilMs: 0,
  dailyQuotaMessage: null,
  customTransport: null,
  sleepImpl: defaultSleep,
  nowImpl: () => Date.now(),
};

export function getGeminiMaxConcurrency(): number {
  return pacer.maxConcurrency;
}

export function setGeminiMaxConcurrency(limit: number): void {
  pacer.maxConcurrency = Math.max(1, Math.min(10, Math.floor(limit)));
}

export function getGeminiCooldownInfo(): {
  coolingDown: boolean;
  remainingMs: number;
  resumeAt: string | null;
  dailyBlocked: boolean;
  dailyMessage: string | null;
} {
  const now = pacer.nowImpl();
  const remainingMs = Math.max(0, pacer.cooldownUntilMs - now);
  const dailyBlocked = pacer.dailyQuotaBlockedUntilMs > now;
  return {
    coolingDown: remainingMs > 0,
    remainingMs,
    resumeAt: remainingMs > 0 ? new Date(pacer.cooldownUntilMs).toISOString() : null,
    dailyBlocked,
    dailyMessage: dailyBlocked ? pacer.dailyQuotaMessage : null,
  };
}

/**
 * Test / operational hooks for deterministic pacing & 429 verification.
 */
export function configureGeminiPacerForTesting(opts: {
  transport?: GeminiTransportFn | null;
  sleep?: (ms: number, signal?: AbortSignal) => Promise<void>;
  now?: () => number;
  maxConcurrency?: number;
}): void {
  if (opts.transport !== undefined) pacer.customTransport = opts.transport;
  if (opts.sleep !== undefined) pacer.sleepImpl = opts.sleep;
  if (opts.now !== undefined) pacer.nowImpl = opts.now;
  if (opts.maxConcurrency !== undefined) setGeminiMaxConcurrency(opts.maxConcurrency);
}

export function resetGeminiPacer(): void {
  pacer.maxConcurrency = parseEnvConcurrency();
  pacer.inFlight = 0;
  pacer.waitQueue = [];
  pacer.cooldownUntilMs = 0;
  pacer.dailyQuotaBlockedUntilMs = 0;
  pacer.dailyQuotaMessage = null;
  pacer.customTransport = null;
  pacer.sleepImpl = defaultSleep;
  pacer.nowImpl = () => Date.now();
}

async function acquireSlot(): Promise<void> {
  if (pacer.inFlight < pacer.maxConcurrency) {
    pacer.inFlight++;
    return;
  }
  await new Promise<void>((resolve) => {
    pacer.waitQueue.push(() => {
      pacer.inFlight++;
      resolve();
    });
  });
}

function releaseSlot(): void {
  pacer.inFlight = Math.max(0, pacer.inFlight - 1);
  const next = pacer.waitQueue.shift();
  if (next) next();
}

export function createGeminiClient(): { ai: GoogleGenAI; model: string } {
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  const model = getConfiguredGeminiModel();

  if (!apiKey) {
    throw new GeminiScreeningError(
      'GEMINI_API_KEY is not configured on the server. Add GEMINI_API_KEY in AI Studio Settings > Secrets (or your deployment environment variables) and retry.',
      'MISSING_API_KEY',
      false
    );
  }

  // Explicitly disable SDK internal retries (attempts: 1) so retry loops NEVER multiply!
  const ai = new GoogleGenAI({
    apiKey,
    httpOptions: {
      headers: {
        'User-Agent': 'aistudio-build',
      },
      retryOptions: {
        attempts: 1,
      },
    },
  });

  return { ai, model };
}

export interface PacedGeminiCallOptions {
  operation: 'screen' | 'extract_criteria' | 'ocr' | 'test';
  model?: string;
  contents: any;
  systemInstruction?: string;
  responseSchema?: Record<string, any>;
  timeoutMs?: number;
  maxAttempts?: number;
  /**
   * Maximum provider-requested wait time we will sleep inline before returning a pause error to the caller.
   * For interactive queues, returning early with resumeAt lets the UI pause cleanly without blocking HTTP.
   * If set to e.g. 65000, the pacer sleeps the full provider-requested delay (never earlier!).
   */
  maxInlineWaitMs?: number;
  externalSignal?: AbortSignal;
}

/**
 * Single shared server-side Gemini caller used by screening, OCR, JD extraction, and connection tests.
 * - Enforces shared concurrency limit (default 1 in-flight call)
 * - Disables SDK internal retries (attempts: 1) so retries never multiply
 * - Honours provider Retry-After / RetryInfo minimum delay globally via cooldownUntilMs
 * - Stops automatic retries immediately on daily / zero-allocation quota errors
 * - Uses AbortController + clearTimeout in finally to cancel timed-out calls cleanly
 */
export async function callGeminiPacedJson<T>(options: PacedGeminiCallOptions): Promise<T> {
  const model = options.model || getConfiguredGeminiModel();
  const timeoutMs = options.timeoutMs ?? 60_000;
  const maxAttempts = Math.max(1, options.maxAttempts ?? 3);
  const maxInlineWaitMs = options.maxInlineWaitMs ?? 15_000;

  let ai: GoogleGenAI | null = null;
  if (!pacer.customTransport) {
    ai = createGeminiClient().ai;
  }

  let lastErr: GeminiScreeningError | null = null;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    // Check if an active cooldown window from a prior 429 is still in effect
    const nowBefore = pacer.nowImpl();
    if (pacer.cooldownUntilMs > nowBefore) {
      const waitNeeded = pacer.cooldownUntilMs - nowBefore;
      if (waitNeeded > maxInlineWaitMs) {
        const resumeAt = new Date(pacer.cooldownUntilMs).toISOString();
        throw new GeminiScreeningError(
          `Gemini rate-limit cooldown active. Next request can resume in ${Math.ceil(waitNeeded / 1000)}s (at ${new Date(resumeAt).toLocaleTimeString()}).`,
          'QUOTA_TEMPORARY',
          true,
          {
            httpStatus: 429,
            retryAfterMs: waitNeeded,
            resumeAt,
            quotaScope: 'temporary',
            pauseQueue: true,
          }
        );
      }
      await pacer.sleepImpl(waitNeeded, options.externalSignal);
    }

    await acquireSlot();
    let slotHeld = true;
    const releaseIfHeld = () => {
      if (slotHeld) {
        slotHeld = false;
        releaseSlot();
      }
    };

    const controller = new AbortController();
    let timedOut = false;
    const onExternalAbort = () => controller.abort();
    options.externalSignal?.addEventListener('abort', onExternalAbort, { once: true });

    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);

    let pendingRetrySleepMs: number | null = null;

    try {
      const supportsThinkingLevel = /^gemini-[34]/i.test(model);
      const config: Record<string, any> = {
        ...(options.systemInstruction ? { systemInstruction: options.systemInstruction } : {}),
        ...(supportsThinkingLevel
          ? {
              thinkingConfig: {
                thinkingLevel: ThinkingLevel.LOW,
              },
            }
          : {}),
        responseMimeType: 'application/json',
        ...(options.responseSchema ? { responseSchema: options.responseSchema } : {}),
        abortSignal: controller.signal,
      };

      const response = pacer.customTransport
        ? await pacer.customTransport({
            model,
            contents: options.contents,
            config,
            signal: controller.signal,
          })
        : await ai!.models.generateContent({
            model,
            contents: options.contents,
            config,
          });

      const rawText = response?.text?.trim();
      if (!rawText) {
        throw new GeminiScreeningError(
          'Gemini returned an empty response. Candidate was left unscored.',
          'EMPTY_RESPONSE',
          true
        );
      }

      let parsed: any;
      try {
        parsed = JSON.parse(rawText);
      } catch {
        throw new GeminiScreeningError(
          'Gemini returned malformed JSON that could not be validated. Candidate was left unscored.',
          'INVALID_JSON',
          true
        );
      }

      if (!parsed || typeof parsed !== 'object') {
        throw new GeminiScreeningError(
          'Gemini returned an invalid structured payload. Candidate was left unscored.',
          'INVALID_PAYLOAD',
          true
        );
      }

      return parsed as T;
    } catch (err: any) {
      const classified = timedOut
        ? new GeminiScreeningError(
            `Gemini request timed out after ${Math.round(timeoutMs / 1000)}s while querying "${model}" and was cancelled.`,
            'TIMEOUT',
            true,
            { httpStatus: 504 }
          )
        : classifyGeminiError(err, model);

      lastErr = classified;

      // Daily / zero-allocation quota: NEVER retry automatically!
      if (classified.code === 'QUOTA_DAILY_OR_ZERO') {
        pacer.dailyQuotaBlockedUntilMs = pacer.nowImpl() + 5 * 60_000;
        pacer.dailyQuotaMessage = classified.message;
        throw classified;
      }

      // Temporary 429 / unspecified 429: ALWAYS record global cooldown for provider's minimum delay!
      if (classified.code === 'QUOTA_TEMPORARY' || classified.code === 'QUOTA_UNSPECIFIED') {
        const providerWaitMs = classified.retryAfterMs ?? 30_000;
        const nextAllowed = pacer.nowImpl() + providerWaitMs;
        if (nextAllowed > pacer.cooldownUntilMs) {
          pacer.cooldownUntilMs = nextAllowed;
        }
        classified.resumeAt = new Date(pacer.cooldownUntilMs).toISOString();
        classified.retryAfterMs = Math.max(0, pacer.cooldownUntilMs - pacer.nowImpl());

        // If waiting exceeds maxInlineWaitMs OR no more attempts remain, pause immediately without wasting a request!
        if (attempt >= maxAttempts || classified.retryAfterMs > maxInlineWaitMs) {
          throw classified;
        }

        // Wait AT LEAST the provider's minimum delay (after releasing concurrency slot)
        pendingRetrySleepMs = classified.retryAfterMs;
      } else if (attempt < maxAttempts && classified.retryable) {
        // Other retryable transient failures (503, timeout, empty/malformed JSON): bounded exponential backoff with jitter
        const baseBackoff = Math.min(20_000, 1500 * Math.pow(2, attempt - 1));
        const jitter = Math.floor(Math.random() * 600);
        const waitMs = Math.max(classified.retryAfterMs ?? 0, baseBackoff + jitter);
        if (waitMs > maxInlineWaitMs) {
          throw classified;
        }
        pendingRetrySleepMs = waitMs;
      } else {
        throw classified;
      }
    } finally {
      clearTimeout(timer);
      options.externalSignal?.removeEventListener('abort', onExternalAbort);
      releaseIfHeld();
    }

    if (pendingRetrySleepMs !== null) {
      await pacer.sleepImpl(pendingRetrySleepMs, options.externalSignal);
    }
  }

  throw lastErr || new GeminiScreeningError('Gemini request failed.', 'UPSTREAM_ERROR', true);
}
