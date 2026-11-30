import {
  JobPosting,
  Resume,
  CreateJobInput,
  ScreeningProgress,
  ExtractedCriteriaResponse,
  GeminiConnectionTestResult,
  BatchUploadOutcomeItem,
  JobCriteria,
  LocationPreference,
} from '../types';

const TOKEN_KEY = 'okos_talentiq_session_token';

function parseContentDispositionFilename(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const utf8Match = header.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8Match && utf8Match[1]) {
    try {
      return decodeURIComponent(utf8Match[1].replace(/["']/g, ''));
    } catch {
      // fall through
    }
  }
  const plainMatch = header.match(/filename="?([^";]+)"?/i);
  if (plainMatch && plainMatch[1]) {
    return plainMatch[1].trim();
  }
  return fallback;
}

function triggerBlobDownload(blob: Blob, filename: string): void {
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  setTimeout(() => URL.revokeObjectURL(objectUrl), 10_000);
}

export interface ScreeningBatchResult {
  screenedCount: number;
  succeededCount: number;
  failedCount: number;
  incompleteCount?: number;
  paused?: boolean;
  pauseReason?: string | null;
  pauseCode?: string | null;
  quotaScope?: 'temporary' | 'daily_or_zero' | 'unspecified' | null;
  retryAfterSeconds?: number | null;
  resumeAt?: string | null;
  resumes: Resume[];
}

export const api = {
  // Authentication & Session
  getToken(): string | null {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },

  setToken(token: string): void {
    try {
      localStorage.setItem(TOKEN_KEY, token);
    } catch {
      // ignore
    }
  },

  clearToken(): void {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      // ignore
    }
  },

  getAuthHeaders(): Record<string, string> {
    const token = this.getToken();
    return token ? { Authorization: `Bearer ${token}`, 'x-app-token': token } : {};
  },

  async login(password: string): Promise<{ success: boolean; token: string }> {
    let res: Response;
    try {
      res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      });
    } catch (networkErr: any) {
      throw new Error(
        `Connection error: Could not reach the server (${networkErr?.message || 'Network unreachable'}).`
      );
    }

    if (!res.ok) {
      if (res.status === 404) {
        throw new Error(
          'Backend server is not reachable (HTTP 404 on /api/auth/login). Please deploy this full-stack app on a Node.js host or proxy /api requests.'
        );
      }
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || `Authentication failed (Server returned HTTP ${res.status}).`);
    }

    const data = await res.json();
    if (data.token) {
      this.setToken(data.token);
    }
    return data;
  },

  async checkAuth(): Promise<{ authenticated: boolean; configured: boolean }> {
    try {
      const res = await fetch('/api/auth/check', {
        headers: this.getAuthHeaders(),
      });
      if (!res.ok) return { authenticated: false, configured: true };
      const data = await res.json();
      const authenticated = Boolean(data.authenticated);
      if (!authenticated) {
        this.clearToken();
      }
      return {
        authenticated,
        configured: data.configured !== false,
      };
    } catch {
      return { authenticated: false, configured: true };
    }
  },

  async logout(): Promise<void> {
    try {
      await fetch('/api/auth/logout', {
        method: 'POST',
        headers: this.getAuthHeaders(),
      });
    } catch {
      // ignore
    } finally {
      this.clearToken();
    }
  },

  // Gemini Connection Test
  async testGeminiConnection(): Promise<GeminiConnectionTestResult> {
    const res = await fetch('/api/gemini/test', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: '{}',
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    const contentType = res.headers.get('content-type') || 'unknown';
    const rawText = await res.text().catch(() => '');
    let data: GeminiConnectionTestResult | null = null;
    if (rawText.trim()) {
      try {
        data = JSON.parse(rawText) as GeminiConnectionTestResult;
      } catch {
        data = null;
      }
    }
    if (!data || typeof data !== 'object' || typeof data.ok !== 'boolean') {
      const bodyKind = !rawText.trim()
        ? 'empty body'
        : /^\s*</.test(rawText) || contentType.includes('text/html')
        ? 'HTML page instead of JSON'
        : 'non-JSON body';
      return {
        ok: false,
        model: 'unknown',
        latencyMs: 0,
        httpStatus: res.status,
        message: `Server returned HTTP ${res.status} (${contentType}, ${bodyKind}) while testing Gemini connection.`,
      };
    }
    return data;
  },

  // Extract structured criteria from Job Description
  async extractCriteria(payload: {
    title?: string;
    description: string;
    manualCriteria?: Partial<JobCriteria>;
    existingCriteria?: Partial<JobCriteria>;
    existingLocation?: Partial<LocationPreference>;
  }): Promise<ExtractedCriteriaResponse> {
    const manualCriteria = payload.manualCriteria || payload.existingCriteria;
    const res = await fetch('/api/jobs/extract-criteria', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify({
        title: payload.title,
        description: payload.description,
        manualCriteria,
        existingCriteria: payload.existingCriteria,
        existingLocation: payload.existingLocation,
      }),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'Failed to extract criteria with Gemini');
    }
    return res.json();
  },

  // Jobs
  async getJobs(): Promise<JobPosting[]> {
    const res = await fetch('/api/jobs', {
      headers: this.getAuthHeaders(),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) throw new Error('Failed to load job postings');
    return res.json();
  },

  async getJob(id: string): Promise<{ job: JobPosting; resumes: Resume[] }> {
    const res = await fetch(`/api/jobs/${id}`, {
      headers: this.getAuthHeaders(),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) throw new Error('Failed to load job details');
    return res.json();
  },

  async createJob(data: CreateJobInput): Promise<JobPosting> {
    const res = await fetch('/api/jobs', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(data),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'Failed to create job posting');
    }
    return res.json();
  },

  async updateJob(
    id: string,
    data: CreateJobInput
  ): Promise<JobPosting & { criteriaChanged?: boolean; markedOutdated?: number }> {
    const res = await fetch(`/api/jobs/${id}`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(data),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'Failed to update job posting');
    }
    return res.json();
  },

  async deleteJob(id: string): Promise<void> {
    const res = await fetch(`/api/jobs/${id}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) throw new Error('Failed to delete job posting');
  },

  // Resumes upload, paste, OCR retry & replacement text
  async uploadResumes(
    jobId: string,
    files: File[]
  ): Promise<{
    added: Resume[];
    errors: { filename: string; error: string }[];
    outcomes: BatchUploadOutcomeItem[];
    duplicateWarnings: string[];
    totalUploaded: number;
    successful: number;
  }> {
    if (files.length > 50) {
      throw new Error(
        `Batch upload limit exceeded: You attempted to upload ${files.length} files. The maximum per batch is 50 files. Please upload your resumes in multiple batches.`
      );
    }

    const formData = new FormData();
    for (const file of files) {
      formData.append('files', file);
    }

    const res = await fetch(`/api/jobs/${jobId}/resumes/upload`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: formData,
    });

    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'Failed to upload resumes');
    }
    return res.json();
  },

  async pasteResume(
    jobId: string,
    candidateName: string,
    pastedText: string
  ): Promise<Resume & { duplicateWarning?: string | null }> {
    const res = await fetch(`/api/jobs/${jobId}/resumes/paste`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify({ candidateName, pastedText }),
    });

    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'Failed to save pasted resume');
    }
    return res.json();
  },

  async retryResumeOcr(
    resumeId: string
  ): Promise<{ success: boolean; resume: Resume; warnings: string[]; missingPages: number[] }> {
    const res = await fetch(`/api/resumes/${resumeId}/retry-ocr`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'Failed to retry OCR');
    }
    return res.json();
  },

  async replaceResumeText(
    resumeId: string,
    text: string,
    candidateName?: string
  ): Promise<{ success: boolean; resume: Resume }> {
    const res = await fetch(`/api/resumes/${resumeId}/text`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify({ text, candidateName }),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'Failed to save replacement resume text');
    }
    return res.json();
  },

  // Screening: Stream with real-time live progress & quota pause handling
  async screenResumesStream(
    jobId: string,
    options: { resumeIds?: string[]; rescreenAll?: boolean } | undefined,
    onProgress: (prog: ScreeningProgress) => void
  ): Promise<ScreeningBatchResult> {
    const safePayload: { resumeIds?: string[]; rescreenAll?: boolean } = {};
    if (options && typeof options === 'object' && !('nativeEvent' in options) && !('target' in options)) {
      if (Array.isArray(options.resumeIds)) safePayload.resumeIds = options.resumeIds;
      if (typeof options.rescreenAll === 'boolean') safePayload.rescreenAll = options.rescreenAll;
    }

    const res = await fetch(`/api/jobs/${jobId}/screen-stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(safePayload),
    });

    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      const msg = typeof err.error === 'string' ? err.error : 'Failed to initialize screening process';
      throw new Error(msg);
    }

    const reader = res.body?.getReader();
    if (!reader) {
      return this.screenResumes(jobId, safePayload);
    }

    const decoder = new TextDecoder();
    let buffer = '';
    let finalResult: ScreeningBatchResult | null = null;
    let streamError: string | null = null;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        const trimmed = line.trim();
        if (trimmed.startsWith('data: ')) {
          let data: any = null;
          try {
            data = JSON.parse(trimmed.slice(6));
          } catch (e: any) {
            console.error('Error parsing SSE event:', typeof e?.message === 'string' ? e.message : 'Parse error');
            continue;
          }

          if (data.type === 'start') {
            onProgress({ screened: 0, total: data.total, succeeded: 0, failed: 0 });
          } else if (data.type === 'progress') {
            onProgress({
              screened: data.screened,
              total: data.total,
              succeeded: data.succeeded,
              failed: data.failed,
              candidateName: data.candidateName,
            });
          } else if (data.type === 'paused') {
            onProgress({
              screened: data.screened,
              total: data.total,
              succeeded: data.succeeded,
              failed: data.failed,
              paused: true,
              pauseReason: data.reason,
              pauseCode: data.code,
              quotaScope: data.quotaScope,
              retryAfterSeconds: data.retryAfterSeconds,
              resumeAt: data.resumeAt,
            });
          } else if (data.type === 'complete') {
            finalResult = {
              screenedCount: data.screenedCount ?? 0,
              succeededCount: data.succeededCount ?? data.screenedCount ?? 0,
              failedCount: data.failedCount ?? 0,
              incompleteCount: data.incompleteCount ?? 0,
              paused: Boolean(data.paused),
              pauseReason: data.pauseReason ?? null,
              pauseCode: data.pauseCode ?? null,
              quotaScope: data.quotaScope ?? null,
              retryAfterSeconds: data.retryAfterSeconds ?? null,
              resumeAt: data.resumeAt ?? null,
              resumes: data.resumes || [],
            };
          } else if (data.type === 'error') {
            streamError = typeof data.error === 'string' ? data.error : 'Screening error encountered';
          }
        }
      }
    }

    if (streamError) {
      throw new Error(streamError);
    }

    if (!finalResult) {
      const refreshed = await this.getJob(jobId);
      const succeededCount = refreshed.resumes.filter((r) => r.assessment_status === 'current').length;
      const failedCount = refreshed.resumes.filter((r) => r.assessment_status === 'failed').length;
      return {
        screenedCount: succeededCount + failedCount,
        succeededCount,
        failedCount,
        resumes: refreshed.resumes,
      };
    }

    return finalResult;
  },

  // Screening: Standard non-streaming endpoint (uses same shared paced coordinator)
  async screenResumes(
    jobId: string,
    options?: { resumeIds?: string[]; rescreenAll?: boolean }
  ): Promise<ScreeningBatchResult> {
    const safePayload: { resumeIds?: string[]; rescreenAll?: boolean } = {};
    if (options && typeof options === 'object' && !('nativeEvent' in options) && !('target' in options)) {
      if (Array.isArray(options.resumeIds)) safePayload.resumeIds = options.resumeIds;
      if (typeof options.rescreenAll === 'boolean') safePayload.rescreenAll = options.rescreenAll;
    }

    const res = await fetch(`/api/jobs/${jobId}/screen`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(safePayload),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      const msg = typeof err.error === 'string' ? err.error : 'Failed to screen resumes';
      throw new Error(msg);
    }
    const data = await res.json();
    return {
      screenedCount: data.screenedCount ?? 0,
      succeededCount: data.succeededCount ?? data.screenedCount ?? 0,
      failedCount: data.failedCount ?? 0,
      incompleteCount: data.incompleteCount ?? 0,
      paused: Boolean(data.paused),
      pauseReason: data.pauseReason ?? null,
      pauseCode: data.pauseCode ?? null,
      quotaScope: data.quotaScope ?? null,
      retryAfterSeconds: data.retryAfterSeconds ?? null,
      resumeAt: data.resumeAt ?? null,
      resumes: data.resumes || [],
    };
  },

  // Shortlisting
  async toggleShortlist(resumeId: string, shortlisted: boolean): Promise<Resume> {
    const res = await fetch(`/api/resumes/${resumeId}/shortlist`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify({ shortlisted }),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) throw new Error('Failed to update shortlist status');
    return res.json();
  },

  async deleteResume(resumeId: string): Promise<void> {
    const res = await fetch(`/api/resumes/${resumeId}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) throw new Error('Failed to delete resume');
  },

  async clearAllResumes(jobId: string): Promise<{ success: boolean; count: number }> {
    const res = await fetch(`/api/jobs/${jobId}/resumes`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'Failed to clear resumes');
    }
    return res.json();
  },

  // Authenticated header-based file downloads (ZERO session tokens in URLs!)
  async downloadShortlistedZip(jobId: string, all: boolean = false): Promise<void> {
    const res = await fetch(`/api/jobs/${jobId}/download-shortlisted?all=${all ? 'true' : 'false'}`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const errText = await res.text().catch(() => '');
      throw new Error(errText || 'Failed to download shortlisted ZIP');
    }
    const blob = await res.blob();
    const filename = parseContentDispositionFilename(
      res.headers.get('Content-Disposition'),
      `Okos_TalentIQ_Shortlisted_${jobId}.zip`
    );
    triggerBlobDownload(blob, filename);
  },

  async downloadResumeFile(resumeId: string, fallbackName?: string): Promise<void> {
    const res = await fetch(`/api/resumes/${resumeId}/file`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });
    if (res.status === 401) throw new Error('AUTH_REQUIRED');
    if (!res.ok) {
      const errText = await res.text().catch(() => '');
      throw new Error(errText || 'Failed to download resume file');
    }
    const blob = await res.blob();
    const filename = parseContentDispositionFilename(
      res.headers.get('Content-Disposition'),
      fallbackName || `Candidate_${resumeId}.pdf`
    );
    triggerBlobDownload(blob, filename);
  },
};
